"""EnronQA（Enron の 150 人の受信箱．p0004）のデータ準備（制御点のコンテナで `atrium data enronqa <step>` から実行する）．

段（各段は冪等で，成果物があれば飛ばす）:

    fetch      Hugging Face から parquet を取得する（raw/．リビジョンは data.enronqa.hf_revision に固定）
    corpus     受信箱ごとにメールを corpus/<inbox>/chunk/<inbox>.jsonl へ書く（MedRAG の chunk と同じ書式）
    embed      メールを arctic-embed で埋め込み，corpus/<inbox>/emb/<inbox>.f16.npy に fp16 で保存する
    questions  評価（test）・公開情報の大きさの選択（dev）・中央の分類器の学習（train）の質問を抜き出す
    queries    抜き出した全質問のクエリ埋め込み
    holdout    test の受信箱ごとの並べ替えの 21〜40 番目の質問（holdout．d0009 A3．判定専用）を別のファイルへ追加する
    holdout-queries  holdout のクエリ埋め込みを queries/holdout/ へ書く（既存の queries/ は変えない）
    holdout2   test の受信箱ごとの並べ替えの 41〜60 番目の質問（holdout2．d0009 B3．判定専用）を別のファイルへ追加する
    holdout2-queries  holdout2 のクエリ埋め込みを queries/holdout2/ へ書く
    holdout3   test の受信箱ごとの並べ替えの 61〜80 番目の質問（holdout3．d0009 B3_inbox_context_live．判定専用）を別のファイルへ追加する
    holdout3-queries  holdout3 のクエリ埋め込みを queries/holdout3/ へ書く
    holdout4   test の受信箱ごとの並べ替えの 81〜100 番目の質問（holdout4．d0010 A2．判定専用）を別のファイルへ追加する
    holdout4-queries  holdout4 のクエリ埋め込みを queries/holdout4/ へ書く
    holdout5   test の受信箱ごとの並べ替えの 101〜120 番目の質問（holdout5．Iteration 74．判定専用）を別のファイルへ追加する
    holdout5-queries  holdout5 のクエリ埋め込みを queries/holdout5/ へ書く
    dup-evidence  除外した問（根拠のメールが別の受信箱にもある test の問）から受信箱ごとに最大 20 問を取る質問集合 dup_evidence（HD．d0010 C1）を別のファイルへ追加する
    dup-evidence-queries  dup_evidence のクエリ埋め込みを queries/dup_evidence/ へ書く
    holdout-q  holdout と holdout2 を連結した質問集合 holdout_q（質問とクエリ埋め込みを queries/holdout_q/ へ．d0009 B3）
    labels     関連ラベル（質問 → 正解のメールの受信箱）と分割（train / val / test）
    shards     受信箱ごとのシャード（本文と埋め込みは corpus への symlink）と，公開情報（Advert）

データの扱い:
- 3 つの分割は同じ 73,772 通のメールを持ち，質問だけを分けている（results/20261009_eq0_data_check）．
  検索の対象は全メールで，質問は分割ごとに抜き出す．
- 他の受信箱に Jaccard 類似度 duplicate_jaccard 以上のメールがある質問は除く（ラベルの雑音．p0004 §7.2 の V3）．
- メールの本文の "File:" の行（受信箱のファイルのパス）はデータセットの付属情報であり，実際のメールには無い．
  受信箱の名前がそのまま書かれているので，検索・回答・公開情報の全てから除く．
- 本文は制御点のデータディレクトリにだけ置き，results/ と git には入れない（p0004 §2.3）．
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from atrium.arrays import F32Array
from atrium.benchmarks import Question, write_questions
from atrium.config import AtriumConfig, EnronqaDataConfig
from atrium.data_medrag import STAMP
from atrium.manifest import (
    SHARD_SPEC_FILENAME,
    Advert,
    ChunkFile,
    Manifest,
    ShardSpec,
    write_json_model,
)
from atrium.merge import SourcedDoc
from atrium.paths import DatasetPaths
from atrium.protocol import DocOut
from atrium.routing.advert import tokenize

logger = logging.getLogger(__name__)

RAW_DIRNAME = "raw"
SPLITS = ("train", "dev", "test")
# 分割ごとの質問の置き場所（test は既存の質問者・分析が読む questions.jsonl）
QUESTION_FILES = {
    "test": "questions.jsonl",
    "dev": "dev_questions.jsonl",
    "train": "train_questions.jsonl",
    "holdout": "holdout_questions.jsonl",
    "holdout2": "holdout2_questions.jsonl",
    # holdout と holdout2 を 1 つの実行で流すための連結（d0009 B3．gold は holdout・holdout2 のものをそのまま使う）
    "holdout_q": "holdout_q_questions.jsonl",
    # holdout3（d0009 B3_inbox_context_live．Iteration 43）：同じ並べ替えの 61〜80 番目
    "holdout3": "holdout3_questions.jsonl",
    # holdout4（d0010 A2．Iteration 50）：同じ並べ替えの 81〜100 番目
    "holdout4": "holdout4_questions.jsonl",
    # holdout5（Iteration 74．p2p.low_confidence_reexplore）：同じ並べ替えの 101〜120 番目
    "holdout5": "holdout5_questions.jsonl",
    # dup_evidence（HD．d0010 C1 の duplicated_evidence．Iteration 60）：除外した（根拠が別の受信箱にもある）問
    "dup_evidence": "dup_evidence_questions.jsonl",
}
GOLD_FILE = "gold.jsonl"
# holdout（d0009 A3）：新しく分けた質問．gold.jsonl は変えず，別のファイルに足す（質問の ID は enronqa/holdout/<行>-<番号>）
HOLDOUT_GOLD_FILE = "holdout_gold.jsonl"
# holdout2（d0009 B3．Iteration 24）：holdout の次の 20 問．holdout と同じ手順・同じ並べ替えの続きで，gold は別のファイルに足す
HOLDOUT2_GOLD_FILE = "holdout2_gold.jsonl"
# holdout3（d0009 B3_inbox_context_live．Iteration 43）：holdout2 の次の 20 問（添字 60〜79）
HOLDOUT3_GOLD_FILE = "holdout3_gold.jsonl"
# holdout4（d0010 A2．Iteration 50）：holdout3 の次の 20 問（添字 80〜99）
HOLDOUT4_GOLD_FILE = "holdout4_gold.jsonl"
# holdout5（Iteration 74）：holdout4 の次の 20 問（添字 100〜119）
HOLDOUT5_GOLD_FILE = "holdout5_gold.jsonl"
# dup_evidence（d0010 C1．Iteration 60）：除外のメールの test の質問を受信箱ごとに最大 DUP_EVIDENCE_PER_INBOX 問（test・H の受信箱あたりの数と同じ）
DUP_EVIDENCE_GOLD_FILE = "dup_evidence_gold.jsonl"
DUP_EVIDENCE_PER_INBOX = 20
# holdout は test の並べ替えの先頭 test_per_inbox 問を飛ばし，次の HOLDOUT_PER_INBOX 問を取る（20 問に満たない受信箱は取れる分だけ）．
# holdout2 はさらに HOLDOUT_PER_INBOX 問を飛ばした次の HOLDOUT_PER_INBOX 問（添字 40〜59）
HOLDOUT_PER_INBOX = 20
# 追加の質問集合の名前 → gold のファイル名，および test の並べ替えで test_per_inbox 問の後に飛ばす HOLDOUT_PER_INBOX 問の塊の数
EXTRA_SPLIT_GOLD_FILES = {
    "holdout": HOLDOUT_GOLD_FILE,
    "holdout2": HOLDOUT2_GOLD_FILE,
    "holdout3": HOLDOUT3_GOLD_FILE,
    "holdout4": HOLDOUT4_GOLD_FILE,
    "holdout5": HOLDOUT5_GOLD_FILE,
    "dup_evidence": DUP_EVIDENCE_GOLD_FILE,
}
EXTRA_SPLIT_SKIPPED_BLOCKS = {
    "holdout": 0,
    "holdout2": 1,
    "holdout3": 2,
    "holdout4": 3,
    "holdout5": 4,
}
# 分割の名前 → labels/split.json のキー（既存の train_router・分析と同じ名前）
SPLIT_KEYS = {"train": "train", "dev": "val", "test": "test"}
HEADER_SEPARATOR = "====================================="
FILE_LINE = re.compile(r"^File: .*$", re.MULTILINE)
SUBJECT_PREFIX = re.compile(r"^\s*((re|fw|fwd)\s*:\s*)+", re.IGNORECASE)
# 重複の検出（MinHash の LSH で候補を出し，正確な Jaccard で確かめる）
MINHASH_PERMS = 128
LSH_BANDS = 32
MERSENNE_PRIME = (1 << 61) - 1
# 語のスケッチから除く短い語の長さ（2 文字以下は意味が薄い）
MIN_TERM_LENGTH = 3
KMEANS_ITERATIONS = 20


@dataclass(frozen=True)
class Email:
    """受信箱のメール 1 通（本文は "File:" の行を除いたもの）．"""

    path: str
    inbox: str
    subject: str
    text: str


def _raw_files(paths: DatasetPaths, split: str) -> list[Path]:
    return sorted((paths.root / RAW_DIRNAME / "data").glob(f"{split}-*.parquet"))


def _read_split(paths: DatasetPaths, split: str, columns: list[str]) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    rows: list[dict[str, Any]] = []
    for f in _raw_files(paths, split):
        rows.extend(pq.read_table(f, columns=columns).to_pylist())
    return rows


def clean_email(raw: str) -> tuple[str, str]:
    """データセットのメールの文字列から（件名，"File:" の行を除いた本文）を返す．"""
    text = FILE_LINE.sub("", raw)
    first = raw.split("\n", 1)[0]
    subject = first[len("Subject:") :].strip() if first.startswith("Subject:") else ""
    return subject, text


def tokens(text: str) -> list[str]:
    """小文字の英数字の語に分ける（atrium.routing.advert.tokenize と同じ）．"""
    return tokenize(text)


def fetch(cfg: AtriumConfig, paths: DatasetPaths) -> None:
    """parquet を raw/ へ取得する（固定のリビジョン．匿名で取得する）．"""
    e = cfg.data.require_enronqa()
    if all(_raw_files(paths, s) for s in SPLITS):
        return
    from huggingface_hub import snapshot_download

    snapshot_download(
        e.hf_repo,
        repo_type="dataset",
        revision=e.hf_revision,
        local_dir=paths.root / RAW_DIRNAME,
        token=False,
    )


def read_emails(paths: DatasetPaths) -> list[Email]:
    """全メールを path の順に読む（3 つの分割は同じメールを持つので test から読む）．"""
    rows = _read_split(paths, "test", ["email", "path", "user"])
    out = []
    for r in sorted(rows, key=lambda r: r["path"]):
        subject, text = clean_email(r["email"])
        out.append(Email(path=r["path"], inbox=r["user"], subject=subject, text=text))
    return out


def write_corpus(cfg: AtriumConfig, paths: DatasetPaths) -> None:
    """受信箱ごとのメールを chunk/<inbox>.jsonl に書く（{"id": path, "title": 件名, "content": 本文}）．"""
    e = cfg.data.require_enronqa()
    by_inbox: dict[str, list[Email]] = defaultdict(list)
    for mail in read_emails(paths):
        by_inbox[mail.inbox].append(mail)
    unknown = sorted(set(by_inbox) - set(e.sources))
    if unknown:
        raise ValueError(f"inboxes not in data.enronqa.sources: {unknown}")
    for inbox in e.sources:
        chunk_dir = paths.corpus(inbox) / "chunk"
        if (chunk_dir / STAMP).exists():
            continue
        chunk_dir.mkdir(parents=True, exist_ok=True)
        with (chunk_dir / f"{inbox}.jsonl").open("w", encoding="utf-8") as f:
            for mail in by_inbox[inbox]:
                f.write(
                    json.dumps(
                        {"id": mail.path, "title": mail.subject, "content": mail.text},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        (chunk_dir / STAMP).touch()


def read_inbox(paths: DatasetPaths, inbox: str) -> list[dict[str, str]]:
    """受信箱の chunk を読む（行の順は埋め込みの行と同じ）．"""
    with (paths.corpus(inbox) / "chunk" / f"{inbox}.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def emb_path(paths: DatasetPaths, inbox: str) -> Path:
    """受信箱の埋め込み（fp16）のパス．"""
    return paths.corpus(inbox) / "emb" / f"{inbox}.f16.npy"


def embed_corpus(cfg: AtriumConfig, paths: DatasetPaths) -> None:
    """未埋め込みの受信箱のメールを埋め込む．"""
    from atrium.encoders import ArcticEncoder

    e = cfg.data.require_enronqa()
    todo = [i for i in e.sources if not emb_path(paths, i).exists()]
    if not todo:
        return
    encoder = ArcticEncoder(e.encoder, e.embed_batch_size)
    for n, inbox in enumerate(todo, 1):
        docs = read_inbox(paths, inbox)
        emb = encoder.encode_texts([d["content"] for d in docs]).astype(np.float16)
        out = emb_path(paths, inbox)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp.npy")
        np.save(tmp, emb)
        tmp.replace(out)
        logger.info("embedded %s (%d emails, %d/%d)", inbox, len(docs), n, len(todo))


def _minhash_signatures(token_sets: Sequence[set[str]], seed: int) -> NDArray[np.uint64]:
    """メールごとの MinHash の署名（MINHASH_PERMS 個．語が空のメールは最大値のまま）．種 seed で置換を引く．"""
    rng = np.random.default_rng(seed)
    prime = np.uint64(MERSENNE_PRIME)
    a = rng.integers(1, MERSENNE_PRIME, MINHASH_PERMS, dtype=np.uint64)
    b = rng.integers(0, MERSENNE_PRIME, MINHASH_PERMS, dtype=np.uint64)
    vocab: dict[str, int] = {}
    sigs = np.full((len(token_sets), MINHASH_PERMS), np.iinfo(np.uint64).max, dtype=np.uint64)
    for i, ts in enumerate(token_sets):
        if ts:
            ids = np.array([vocab.setdefault(t, len(vocab)) for t in ts], dtype=np.uint64)
            sigs[i] = ((np.outer(ids, a) + b) % prime).min(axis=0)
    return sigs


def find_cross_inbox_duplicates(
    token_sets: Sequence[set[str]], inboxes: Sequence[str], threshold: float, seed: int
) -> set[int]:
    """他の受信箱に Jaccard 類似度 threshold 以上のメールがあるメールの番号を返す．

    MinHash（MINHASH_PERMS 個）と LSH（LSH_BANDS 帯）で候補の組を出し，正確な Jaccard で確かめる．
    """
    sigs = _minhash_signatures(token_sets, seed)
    rows = MINHASH_PERMS // LSH_BANDS
    dup: set[int] = set()
    for band in range(LSH_BANDS):
        buckets: dict[bytes, list[int]] = defaultdict(list)
        part = sigs[:, band * rows : (band + 1) * rows]
        for i, ts in enumerate(token_sets):
            if ts:
                buckets[part[i].tobytes()].append(i)
        for members in buckets.values():
            if len({inboxes[m] for m in members}) < 2:
                continue
            for x in members:
                if x in dup:
                    continue
                for y in members:
                    if inboxes[y] == inboxes[x]:
                        continue
                    union = len(token_sets[x] | token_sets[y])
                    if union and len(token_sets[x] & token_sets[y]) / union >= threshold:
                        dup.add(x)
                        break
    return dup


def find_duplicate_partners(
    token_sets: Sequence[set[str]], threshold: float, seed: int, targets: Sequence[int]
) -> dict[int, dict[int, float]]:
    """targets の各メールについて，Jaccard 類似度 threshold 以上の他のメール（同じ受信箱の写しも含む）の番号と Jaccard を返す（d0010 C1 の D(q)・E(q)）．

    候補の出し方は find_cross_inbox_duplicates と同じ（同じ種の MinHash と LSH の帯）で，候補は正確な Jaccard で確かめる．
    受信箱の区別は返さない（呼び出し側が受信箱で分ける）．同じ受信箱の写しを含めるのは，E(q) を作るため．
    """
    wanted = set(targets)
    sigs = _minhash_signatures(token_sets, seed)
    rows = MINHASH_PERMS // LSH_BANDS
    found: dict[int, dict[int, float]] = {t: {} for t in wanted}
    for band in range(LSH_BANDS):
        buckets: dict[bytes, list[int]] = defaultdict(list)
        part = sigs[:, band * rows : (band + 1) * rows]
        for i, ts in enumerate(token_sets):
            if ts:
                buckets[part[i].tobytes()].append(i)
        for members in buckets.values():
            for x in (m for m in members if m in wanted):
                for y in members:
                    if y == x or y in found[x]:
                        continue
                    union = len(token_sets[x] | token_sets[y])
                    jaccard = len(token_sets[x] & token_sets[y]) / union if union else 0.0
                    if jaccard >= threshold:
                        found[x][y] = jaccard
    return found


def _per_inbox_limit(e: EnronqaDataConfig, split: str) -> int:
    return {"test": e.test_per_inbox, "dev": e.dev_per_inbox, "train": e.train_per_inbox}[split]


def _duplicate_email_paths(cfg: AtriumConfig, paths: DatasetPaths) -> set[str]:
    """他の受信箱にほぼ同じメールがある（質問から除く）メールの path．"""
    e = cfg.data.require_enronqa()
    emails = read_emails(paths)
    dup_idx = find_cross_inbox_duplicates(
        [set(tokens(m.text.split(HEADER_SEPARATOR, 1)[-1])) for m in emails],
        [m.inbox for m in emails],
        e.duplicate_jaccard,
        cfg.experiment.seed,
    )
    dup_paths = {emails[i].path for i in dup_idx}
    logger.info("excluding questions on %d near-duplicate emails", len(dup_paths))
    return dup_paths


def _pick_questions(
    cfg: AtriumConfig,
    paths: DatasetPaths,
    split: str,
    dup_paths: set[str],
    qid_split: str,
    skip: int,
    take: int,
    only_duplicates: bool = False,
) -> tuple[list[Question], list[dict[str, Any]]]:
    """分割の質問を受信箱ごとに種 experiment.seed で並べ替え，skip 番目から take 問を取る（質問・正解の情報）．

    並べ替えは分割ごとに種から作り直し，受信箱の順に rng.permutation を引く．skip = 0 が従来の抜き出し，
    skip = test_per_inbox が holdout である（同じ並べ替えの続きなので，test と重ならない）．
    only_duplicates=True は逆に dup_paths の質問だけを候補にする（d0010 C1 の dup_evidence．既存の分割には使わない）．
    """
    e = cfg.data.require_enronqa()
    rows = _read_split(
        paths,
        split,
        ["path", "user", "questions", "gold_answers", "alternate_answers", "incorrect_answers"],
    )
    candidates: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for ri, r in enumerate(rows):
        if (r["path"] in dup_paths) != only_duplicates:
            continue
        for qi in range(len(r["questions"])):
            candidates[r["user"]].append((ri, qi))
    rng = np.random.default_rng(cfg.experiment.seed)
    questions: list[Question] = []
    gold: list[dict[str, Any]] = []
    for inbox in e.sources:
        pool = candidates.get(inbox, [])
        picked = sorted(pool[int(i)] for i in rng.permutation(len(pool))[skip : skip + take])
        for ri, qi in picked:
            r = rows[ri]
            qid = f"enronqa/{qid_split}/{ri}-{qi}"
            questions.append(
                Question(
                    qid=qid,
                    bank=inbox,
                    question=r["questions"][qi],
                    options={},
                    answer=r["gold_answers"][qi],
                )
            )
            gold.append(
                {
                    "qid": qid,
                    "split": qid_split,
                    "inbox": inbox,
                    "path": r["path"],
                    "gold_answer": r["gold_answers"][qi],
                    "alternate_answers": list(r["alternate_answers"][qi]),
                    "incorrect_answers": list(r["incorrect_answers"][qi]),
                }
            )
    return questions, gold


def write_questions_files(cfg: AtriumConfig, paths: DatasetPaths) -> None:
    """分割ごとに受信箱あたり最大 N 問を無作為に抜き出す（種は experiment.seed．重複のメールの質問は除く）．"""
    e = cfg.data.require_enronqa()
    bench = paths.questions.parent
    if (bench / GOLD_FILE).exists():
        return
    dup_paths = _duplicate_email_paths(cfg, paths)
    gold: list[dict[str, Any]] = []
    for split in SPLITS:
        questions, split_gold = _pick_questions(
            cfg, paths, split, dup_paths, split, 0, _per_inbox_limit(e, split)
        )
        gold += split_gold
        write_questions(bench / QUESTION_FILES[split], questions)
        logger.info("%s: %d questions", split, len(questions))
    with (bench / GOLD_FILE).open("w", encoding="utf-8") as f:
        for g in gold:
            f.write(json.dumps(g, ensure_ascii=False) + "\n")


def write_holdout_files(cfg: AtriumConfig, paths: DatasetPaths, split: str = "holdout") -> None:
    """test の並べ替えの続きの質問（holdout は 21〜40 番目，holdout2 は 41〜60 番目，holdout3 は 61〜80 番目，holdout4 は 81〜100 番目，holdout5 は 101〜120 番目）を，既存の質問・gold を変えずに別のファイルへ書く（d0009 A3・B3）．

    qid が test・dev・train・他の追加の質問集合（holdout〜holdout5）のどれとも重なれば誤りとして止める．既に書いてあれば飛ばす．
    """
    e = cfg.data.require_enronqa()
    bench = paths.questions.parent
    gold_file = EXTRA_SPLIT_GOLD_FILES[split]
    if (bench / gold_file).exists():
        return
    skip = e.test_per_inbox + EXTRA_SPLIT_SKIPPED_BLOCKS[split] * HOLDOUT_PER_INBOX
    questions, gold = _pick_questions(
        cfg, paths, "test", _duplicate_email_paths(cfg, paths), split, skip, HOLDOUT_PER_INBOX
    )
    from atrium.benchmarks import load_questions

    existing = [QUESTION_FILES[s] for s in (*SPLITS, *EXTRA_SPLIT_GOLD_FILES) if s != split]
    used = {
        q.qid for name in existing if (bench / name).exists() for q in load_questions(bench / name)
    }
    if used & {q.qid for q in questions}:
        raise ValueError(f"{split} qids overlap with the other splits' qids")
    # 同じ受信箱に同じ文面の質問（別のメールについての定型の質問）が test にもある場合は，qid も正解のメールも別なので除かず，件数だけ記録する
    test_pairs = {(q.bank, q.question) for q in load_questions(bench / QUESTION_FILES["test"])}
    same_text = sum((q.bank, q.question) in test_pairs for q in questions)
    logger.info(
        "%s: %d questions have the same text as a test question of the same inbox", split, same_text
    )
    write_questions(bench / QUESTION_FILES[split], questions)
    with (bench / gold_file).open("w", encoding="utf-8") as f:
        for g in gold:
            f.write(json.dumps(g, ensure_ascii=False) + "\n")
    logger.info("%s: %d questions", split, len(questions))


def write_dup_evidence_files(cfg: AtriumConfig, paths: DatasetPaths) -> None:
    """除外のメール（他の受信箱にほぼ同じメールがある）の test の質問を，受信箱ごとに種 experiment.seed の並べ替えの先頭 DUP_EVIDENCE_PER_INBOX 問取り，別のファイルへ書く（d0010 C1）．

    既存の質問・gold は変えない．qid（enronqa/dup_evidence/<行>-<番号>）が既存の全ての質問集合と重なれば誤りとして止める．既に書いてあれば飛ばす．
    """
    from atrium.benchmarks import load_questions

    bench = paths.questions.parent
    if (bench / DUP_EVIDENCE_GOLD_FILE).exists():
        return
    questions, gold = _pick_questions(
        cfg,
        paths,
        "test",
        _duplicate_email_paths(cfg, paths),
        "dup_evidence",
        0,
        DUP_EVIDENCE_PER_INBOX,
        only_duplicates=True,
    )
    existing = [
        QUESTION_FILES[s] for s in (*SPLITS, *EXTRA_SPLIT_GOLD_FILES) if s != "dup_evidence"
    ]
    used = {
        q.qid for name in existing if (bench / name).exists() for q in load_questions(bench / name)
    }
    if used & {q.qid for q in questions}:
        raise ValueError("dup_evidence qids overlap with the other splits' qids")
    write_questions(bench / QUESTION_FILES["dup_evidence"], questions)
    with (bench / DUP_EVIDENCE_GOLD_FILE).open("w", encoding="utf-8") as f:
        for g in gold:
            f.write(json.dumps(g, ensure_ascii=False) + "\n")
    logger.info("dup_evidence: %d questions", len(questions))


def dup_evidence_holders(
    emails: Sequence[Email], gold: Sequence[dict[str, Any]], threshold: float, seed: int
) -> dict[str, dict[str, Any]]:
    """dup_evidence の問ごとに，根拠の持ち主の集合 D(q)・根拠の写しの全体 E(q) を返す（d0010 C1．本文は返さず path と Jaccard だけ）．

    D(q) は，正解のメール g と Jaccard 類似度 threshold 以上のメール y を持つ，bank 以外の受信箱の集合．
    同じ受信箱の中の写し（inbox(y) = bank）は D(q) に入れず same_inbox_copies に，E(q) は {g} と全ての写し（受信箱を問わない）の path．
    """
    index = {m.path: i for i, m in enumerate(emails)}
    token_sets = [set(tokens(m.text.split(HEADER_SEPARATOR, 1)[-1])) for m in emails]
    targets = sorted({index[g["path"]] for g in gold})
    partners = find_duplicate_partners(token_sets, threshold, seed, targets)
    holders: dict[str, dict[str, Any]] = {}
    for g in gold:
        gi = index[g["path"]]
        copies = [(emails[y], j) for y, j in sorted(partners[gi].items())]
        holders[g["qid"]] = {
            "bank": g["inbox"],
            "gold_path": g["path"],
            "holders": sorted({m.inbox for m, _ in copies if m.inbox != g["inbox"]}),
            "cross_inbox_copies": [
                {"path": m.path, "inbox": m.inbox, "jaccard": round(j, 6)}
                for m, j in copies
                if m.inbox != g["inbox"]
            ],
            "same_inbox_copies": [
                {"path": m.path, "jaccard": round(j, 6)} for m, j in copies if m.inbox == g["inbox"]
            ],
            "evidence_paths": [g["path"], *(m.path for m, _ in copies)],
        }
    return holders


def read_gold(paths: DatasetPaths) -> dict[str, dict[str, Any]]:
    """質問 ID → 正解の情報（受信箱・メールの path・正解・別解・誤答）．holdout・holdout2 の gold があれば加える（d0009 A3・B3）．"""
    gold: dict[str, dict[str, Any]] = {}
    for name in (GOLD_FILE, *EXTRA_SPLIT_GOLD_FILES.values()):
        file = paths.questions.parent / name
        if name == GOLD_FILE or file.exists():
            with file.open(encoding="utf-8") as f:
                gold |= {g["qid"]: g for g in map(json.loads, f)}
    return gold


def load_gold_docs(paths: DatasetPaths, qids: Sequence[str]) -> dict[str, SourcedDoc]:
    """質問 ID → 正解のメール（answer_mode=gold_context の文脈．評価専用）．

    検索を経ない上限の条件を作るためのもので，メールの本文は受信箱の chunk から読む．score は検索を経ないので 0 とする．
    """
    gold = read_gold(paths)
    paths_of_inbox: dict[str, set[str]] = defaultdict(set)
    for qid in qids:
        paths_of_inbox[gold[qid]["inbox"]].add(gold[qid]["path"])
    mails = {
        d["id"]: d
        for inbox, wanted in paths_of_inbox.items()
        for d in read_inbox(paths, inbox)
        if d["id"] in wanted
    }
    docs: dict[str, SourcedDoc] = {}
    for qid in qids:
        g = gold[qid]
        mail = mails[g["path"]]
        doc = DocOut(doc_id=mail["id"], title=mail["title"], content=mail["content"], score=0.0)
        docs[qid] = SourcedDoc(g["inbox"], g["inbox"], doc)
    return docs


def embed_queries(cfg: AtriumConfig, paths: DatasetPaths) -> None:
    """test・dev・train の全ての抜き出した質問を埋め込む（query_ids.json の順）．"""
    from atrium.benchmarks import load_questions
    from atrium.encoders import ArcticEncoder

    e = cfg.data.require_enronqa()
    out = paths.query_embeddings(e.encoder)
    if out.exists():
        return
    questions = [
        q for s in SPLITS for q in load_questions(paths.questions.parent / QUESTION_FILES[s])
    ]
    emb = ArcticEncoder(e.encoder, e.embed_batch_size).encode_queries(
        [q.question for q in questions]
    )
    paths.queries.mkdir(parents=True, exist_ok=True)
    paths.query_ids.write_text(json.dumps([q.qid for q in questions]), encoding="utf-8")
    np.save(out, emb)


def embed_holdout_queries(cfg: AtriumConfig, paths: DatasetPaths, split: str = "holdout") -> None:
    """holdout〜holdout5・dup_evidence の質問のクエリ埋め込みを queries/<split>/ へ書く（既存の queries/ は変えない．query_ids.json の順）．"""
    from atrium.benchmarks import load_questions
    from atrium.encoders import ArcticEncoder

    e = cfg.data.require_enronqa()
    out = paths.split_query_embeddings(split, e.encoder)
    if out.exists():
        return
    questions = load_questions(paths.questions.parent / QUESTION_FILES[split])
    emb = ArcticEncoder(e.encoder, e.embed_batch_size).encode_queries(
        [q.question for q in questions]
    )
    paths.split_queries(split).mkdir(parents=True, exist_ok=True)
    paths.split_query_ids(split).write_text(
        json.dumps([q.qid for q in questions]), encoding="utf-8"
    )
    np.save(out, emb)


def write_holdout_q(cfg: AtriumConfig, paths: DatasetPaths) -> None:
    """holdout と holdout2 を連結した質問集合 holdout_q の質問・クエリ埋め込みを書く（1 つの実行で両方を流すため．既に書いてあれば飛ばす）．

    質問の ID・正解は元のまま（holdout の gold と holdout2 の gold が引ける）．順序は holdout の全問，次に holdout2 の全問．
    """
    from atrium.benchmarks import load_questions

    e = cfg.data.require_enronqa()
    bench = paths.questions.parent
    out = paths.split_query_embeddings("holdout_q", e.encoder)
    if (bench / QUESTION_FILES["holdout_q"]).exists() and out.exists():
        return
    parts = ("holdout", "holdout2")
    questions = [q for name in parts for q in load_questions(bench / QUESTION_FILES[name])]
    if len({q.qid for q in questions}) != len(questions):
        raise ValueError("holdout and holdout2 share qids")
    rows: list[F32Array] = []
    ids: list[str] = []
    for name in parts:
        stored: list[str] = json.loads(paths.split_query_ids(name).read_text(encoding="utf-8"))
        matrix = np.load(paths.split_query_embeddings(name, e.encoder))
        rows.append(matrix)
        ids += stored
    paths.split_queries("holdout_q").mkdir(parents=True, exist_ok=True)
    write_questions(bench / QUESTION_FILES["holdout_q"], questions)
    paths.split_query_ids("holdout_q").write_text(json.dumps(ids), encoding="utf-8")
    np.save(out, np.concatenate(rows))
    logger.info("holdout_q: %d questions", len(questions))


def write_labels(cfg: AtriumConfig, paths: DatasetPaths) -> None:
    """関連ラベル（正解のメールの受信箱 1 個）と分割を書く．"""
    from atrium.labels import write_labels_meta

    # holdout（d0009 A3）は判定専用で，ルーターの学習・ラベルの対象に入れない
    gold = {qid: g for qid, g in read_gold(paths).items() if g["split"] in SPLIT_KEYS}
    paths.labels.parent.mkdir(parents=True, exist_ok=True)
    paths.labels.write_text(
        json.dumps({qid: [g["inbox"]] for qid, g in gold.items()}), encoding="utf-8"
    )
    split: dict[str, list[str]] = {key: [] for key in SPLIT_KEYS.values()}
    for qid, g in gold.items():
        split[SPLIT_KEYS[g["split"]]].append(qid)
    paths.split.write_text(json.dumps(split), encoding="utf-8")
    write_labels_meta(cfg, "enronqa", paths)


# ── 公開情報（Advert）────────────────────────────────────────────────────────


def card_text(subjects: Sequence[str], n: int) -> str:
    """Agent Card の説明文：受信箱で多い件名（RE:・FW: を除く）の上位 n 個を並べる．"""
    counts = Counter(s for s in (SUBJECT_PREFIX.sub("", x).strip() for x in subjects) if s)
    top = [s for s, _ in counts.most_common(n)]
    return "Email inbox. Frequent subjects: " + "; ".join(top)


def term_sketch(texts: Sequence[str], size: int) -> tuple[list[str], list[float]]:
    """語のスケッチ：受信箱の中で多くのメールに現れる語（英語の機能語を除く）と，その語を含むメールの割合．

    他の受信箱の統計（全体の IDF など）を使わず，持ち主が自分のメールだけから計算できる．
    """
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

    df: Counter[str] = Counter()
    for text in texts:
        df.update(
            {
                t
                for t in tokens(text)
                if len(t) >= MIN_TERM_LENGTH and not t.isdigit() and t not in ENGLISH_STOP_WORDS
            }
        )
    top = df.most_common(size)
    n = max(1, len(texts))
    return [t for t, _ in top], [c / n for _, c in top]


def kmeans_centroids(emb: F32Array, n: int, seed: int) -> F32Array:
    """埋め込みの k-means の中心（メールが n 通より少なければメールの数だけ）．"""
    import faiss

    k = min(n, emb.shape[0])
    if k == emb.shape[0]:
        return emb.astype(np.float32)
    km = faiss.Kmeans(emb.shape[1], k, niter=KMEANS_ITERATIONS, seed=seed, spherical=False)
    km.train(np.ascontiguousarray(emb, dtype=np.float32))
    if km.centroids is None:
        raise RuntimeError("k-means did not produce centroids")
    centroids: F32Array = km.centroids
    return centroids


def build_advert(
    cfg: AtriumConfig, docs: Sequence[dict[str, str]], emb: F32Array, card_emb: F32Array
) -> Advert:
    """受信箱 1 個の公開情報を作る（大きさは data.enronqa の card_subjects・term_sketch_size・n_centroids）．"""
    e = cfg.data.require_enronqa()
    terms, weights = term_sketch([d["content"] for d in docs], e.term_sketch_size)
    return Advert(
        terms=terms,
        term_weights=weights,
        centroids=kmeans_centroids(emb, e.n_centroids, cfg.experiment.seed).tolist(),
        card_embedding=card_emb.tolist(),
    )


def build_shards(cfg: AtriumConfig, paths: DatasetPaths) -> Manifest:
    """受信箱ごとに 1 個のシャードを作り，manifest.json を書く（本文と埋め込みは corpus への symlink）．"""
    from atrium.data_medrag import _link
    from atrium.encoders import ArcticEncoder

    e = cfg.data.require_enronqa()
    docs_of = {inbox: read_inbox(paths, inbox) for inbox in e.sources}
    cards = {
        inbox: card_text([d["title"] for d in docs_of[inbox]], e.card_subjects)
        for inbox in e.sources
    }
    card_emb = ArcticEncoder(e.encoder, e.embed_batch_size).encode_texts(
        [cards[i] for i in e.sources]
    )
    shards: list[ShardSpec] = []
    for n, inbox in enumerate(e.sources):
        emb = np.load(emb_path(paths, inbox)).astype(np.float32)
        shard_dir = paths.shards / inbox
        (shard_dir / "chunk").mkdir(parents=True, exist_ok=True)
        (shard_dir / "emb").mkdir(parents=True, exist_ok=True)
        _link(
            paths.corpus(inbox) / "chunk" / f"{inbox}.jsonl", shard_dir / "chunk" / f"{inbox}.jsonl"
        )
        _link(emb_path(paths, inbox), shard_dir / "emb" / f"{inbox}.f16.npy")
        spec = ShardSpec(
            shard_id=inbox,
            source=inbox,
            kind="faiss",
            files=[ChunkFile(name=inbox, n_docs=emb.shape[0])],
            n_docs=emb.shape[0],
            dim=emb.shape[1],
            encoder=e.encoder,
            centroid=emb.mean(axis=0).tolist(),
            description=cards[inbox],
            advert=build_advert(cfg, docs_of[inbox], emb, card_emb[n]),
        )
        write_json_model(shard_dir / SHARD_SPEC_FILENAME, spec)
        shards.append(spec)
    manifest = Manifest(dataset="enronqa", sources=list(e.sources), shards=shards)
    write_json_model(paths.manifest, manifest)
    return manifest
