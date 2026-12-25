"""EnronQA のデータ準備（メールの整形・公開情報・重複の検出・負例の抜き出し）の仕様．"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from atrium import config as atrium_config
from atrium.data_enronqa import (
    card_text,
    clean_email,
    find_cross_inbox_duplicates,
    kmeans_centroids,
    load_gold_docs,
    term_sketch,
)
from atrium.paths import DatasetPaths, dataset_paths
from atrium.train_router import SourceInfo, build_matrix

RAW = (
    "Subject: FW: Ameren\n"
    "Sender: stephanie.panus@enron.com\n"
    "Recipients: ['a@enron.com']\n"
    "File: phanis-s/sent_items/4.\n"
    "=====================================\n"
    "Please forward this message."
)


def test_clean_email_drops_the_file_line_that_names_the_inbox() -> None:
    subject, text = clean_email(RAW)
    assert subject == "FW: Ameren"
    assert "phanis-s" not in text
    assert "Sender: stephanie.panus@enron.com" in text
    assert text.endswith("Please forward this message.")


def test_card_lists_the_most_frequent_subjects_without_reply_prefixes() -> None:
    card = card_text(["RE: Gas deal", "Gas deal", "FW: Gas deal", "Lunch"], n=1)
    assert card == "Email inbox. Frequent subjects: Gas deal"


def test_term_sketch_uses_only_local_document_frequencies_and_skips_stop_words() -> None:
    terms, weights = term_sketch(["the gas price", "gas pipeline", "price of gas 2001"], size=2)
    assert terms == ["gas", "price"]
    assert weights == [1.0, 2 / 3]


def test_kmeans_returns_all_rows_when_the_inbox_is_small() -> None:
    emb = np.eye(3, dtype=np.float32)
    assert np.array_equal(kmeans_centroids(emb, n=8, seed=0), emb)


def test_cross_inbox_duplicates_ignore_copies_within_the_same_inbox() -> None:
    same = {"meeting", "at", "noon", "in", "room", "five"}
    token_sets = [same, set(same), set(same), {"unrelated", "words", "only"}]
    inboxes = ["a", "a", "b", "b"]
    assert find_cross_inbox_duplicates(token_sets, inboxes, threshold=0.9, seed=0) == {0, 1, 2}


def test_ragroute_negative_sampling_keeps_every_positive_pair() -> None:
    sources = [SourceInfo(f"s{i}", "enc", np.zeros(2, np.float32)) for i in range(10)]
    emb = {"enc": np.ones((1, 2), np.float32)}
    x, y = build_matrix(
        ["q"],
        {"q": 0},
        emb,
        sources,
        {"q": ["s3"]},
        pad_dim=2,
        negatives=4,
        rng=np.random.default_rng(0),
    )
    assert x.shape[0] == 5
    assert y.sum() == 1.0


def test_triangular2_scale_matches_torch_and_does_not_overflow_on_long_runs() -> None:
    from atrium.train_router import triangular2_scale

    assert [triangular2_scale(c) for c in (1, 2, 3)] == [1.0, 0.5, 0.25]
    assert triangular2_scale(5000) == 2.0**-1000


def test_load_gold_docs_returns_the_gold_email_of_each_question(tmp_path: Path) -> None:
    paths = dataset_paths(tmp_path, "enronqa")
    paths.questions.parent.mkdir(parents=True)
    gold = [
        {"qid": "q0", "inbox": "a", "path": "a/1"},
        {"qid": "q1", "inbox": "b", "path": "b/9"},
        {"qid": "q2", "inbox": "a", "path": "a/2"},
    ]
    (paths.questions.parent / "gold.jsonl").write_text("\n".join(json.dumps(g) for g in gold))
    for inbox, mails in {"a": ["a/1", "a/2"], "b": ["b/9"]}.items():
        chunk = paths.corpus(inbox) / "chunk"
        chunk.mkdir(parents=True)
        rows = [{"id": m, "title": f"t {m}", "content": f"body {m}"} for m in mails]
        (chunk / f"{inbox}.jsonl").write_text("\n".join(json.dumps(r) for r in rows))

    docs = load_gold_docs(paths, ["q1", "q0"])

    assert list(docs) == ["q1", "q0"]
    assert (docs["q1"].source, docs["q1"].doc.doc_id, docs["q1"].doc.content) == (
        "b",
        "b/9",
        "body b/9",
    )
    assert docs["q0"].doc.title == "t a/1"


def test_holdout_questions_are_the_21st_to_40th_of_the_test_permutation_and_leave_existing_files_alone(
    tmp_path: Path,
) -> None:
    """d0009 A3：holdout は test と同じ並べ替えの続きで，test・dev・train の質問・gold を変えず，qid が重ならない．"""
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq

    from atrium.config import AtriumConfig, load_config
    from atrium.data_enronqa import (
        HOLDOUT_GOLD_FILE,
        QUESTION_FILES,
        read_gold,
        write_holdout_files,
        write_questions_files,
    )
    from tests.conftest import REPO_ROOT

    cfg: AtriumConfig = load_config(REPO_ROOT / "config.yaml")
    enron = cfg.data.require_enronqa().model_copy(update={"sources": ["a", "b"]})
    cfg = cfg.model_copy(update={"data": cfg.data.model_copy(update={"enronqa": enron})})
    paths = dataset_paths(tmp_path, "enronqa")
    raw = paths.root / "raw" / "data"
    raw.mkdir(parents=True)
    counts = {"a": 55, "b": 25}
    rows = [(inbox, i) for inbox, n in counts.items() for i in range(n)]
    table = pa.table(
        {
            "email": [
                f"Subject: s{inbox}{i}\n====\nunique body {inbox} {i} word{i}x{inbox}"
                for inbox, i in rows
            ],
            "path": [f"{inbox}/inbox/{i}." for inbox, i in rows],
            "user": [inbox for inbox, _ in rows],
            "questions": [[f"question {inbox} {i}"] for inbox, i in rows],
            "gold_answers": [[f"answer {i}"] for _, i in rows],
            "alternate_answers": [[["alt"]] for _ in rows],
            "incorrect_answers": [[["wrong"]] for _ in rows],
        }
    )
    for split in ("train", "dev", "test"):
        pq.write_table(table, raw / f"{split}-00000-of-00001.parquet")

    write_questions_files(cfg, paths)
    bench = paths.questions.parent
    before = {name: (bench / name).read_bytes() for name in ("questions.jsonl", "gold.jsonl")}
    write_holdout_files(cfg, paths)

    assert {name: (bench / name).read_bytes() for name in before} == before
    from atrium.benchmarks import load_questions

    test_q = load_questions(bench / QUESTION_FILES["test"])
    holdout_q = load_questions(bench / QUESTION_FILES["holdout"])
    assert not {q.qid for q in test_q} & {q.qid for q in holdout_q}
    assert all(q.qid.startswith("enronqa/holdout/") for q in holdout_q)
    # 受信箱ごとに，test が先頭 20 問・holdout が次の最大 20 問（a は 55 問から 20 + 20，b は 25 問から 20 + 5）
    for inbox, n_holdout in (("a", 20), ("b", 5)):
        assert sum(q.bank == inbox for q in test_q) == 20
        assert sum(q.bank == inbox for q in holdout_q) == n_holdout
    # 同じ並べ替え（種 12）の続き：test の添字と holdout の添字で受信箱の全問のうち最初の 40 問になる
    rng = np.random.default_rng(cfg.experiment.seed)
    for inbox in ("a", "b"):
        order = [int(i) for i in rng.permutation(counts[inbox])]
        expected = {f"{inbox}/inbox/{i}." for i in order[20:40]}
        gold = read_gold(paths)
        got = {g["path"] for g in gold.values() if g["split"] == "holdout" and g["inbox"] == inbox}
        assert got == expected
    assert (bench / HOLDOUT_GOLD_FILE).exists()

    # d0009 B3：holdout2 は同じ並べ替えの 41〜60 番目で，既存のファイル（holdout を含む）を変えず，qid が重ならない
    holdout_before = {
        name: (bench / name).read_bytes() for name in (*before, "holdout_questions.jsonl")
    }
    write_holdout_files(cfg, paths, "holdout2")
    assert {name: (bench / name).read_bytes() for name in holdout_before} == holdout_before
    holdout2_q = load_questions(bench / QUESTION_FILES["holdout2"])
    assert all(q.qid.startswith("enronqa/holdout2/") for q in holdout2_q)
    assert not {q.qid for q in holdout2_q} & {q.qid for q in holdout_q + test_q}
    # a は 55 問から 40 問の後の 15 問，b は 25 問なので 40 問以降が無く 0 問
    assert [sum(q.bank == inbox for q in holdout2_q) for inbox in ("a", "b")] == [15, 0]
    rng = np.random.default_rng(cfg.experiment.seed)
    order_a = [int(i) for i in rng.permutation(counts["a"])]
    got_a = {g["path"] for g in read_gold(paths).values() if g["split"] == "holdout2"}
    assert got_a == {f"a/inbox/{i}." for i in order_a[40:60]}


def test_holdout_q_concatenates_holdout_and_holdout2_questions_and_query_embeddings(
    tmp_path: Path,
) -> None:
    """d0009 B3：holdout_q は holdout の全問，次に holdout2 の全問．質問の ID・クエリ埋め込みの行は元のまま．"""
    from atrium.benchmarks import Question, load_questions, write_questions
    from atrium.config import AtriumConfig, load_config
    from atrium.data_enronqa import QUESTION_FILES, write_holdout_q
    from tests.conftest import REPO_ROOT

    cfg: AtriumConfig = load_config(REPO_ROOT / "config.yaml")
    encoder = cfg.data.require_enronqa().encoder
    paths = dataset_paths(tmp_path, "enronqa")
    bench = paths.questions.parent
    bench.mkdir(parents=True)
    embeddings = {}
    for name, n in (("holdout", 3), ("holdout2", 2)):
        questions = [
            Question(f"enronqa/{name}/{i}", "a", f"q {name} {i}", {}, "x") for i in range(n)
        ]
        write_questions(bench / QUESTION_FILES[name], questions)
        paths.split_queries(name).mkdir(parents=True)
        paths.split_query_ids(name).write_text(json.dumps([q.qid for q in questions]))
        embeddings[name] = np.random.default_rng(len(name)).normal(size=(n, 4)).astype(np.float32)
        np.save(paths.split_query_embeddings(name, encoder), embeddings[name])

    write_holdout_q(cfg, paths)

    combined = load_questions(bench / QUESTION_FILES["holdout_q"])
    assert [q.qid for q in combined] == [
        *(f"enronqa/holdout/{i}" for i in range(3)),
        *(f"enronqa/holdout2/{i}" for i in range(2)),
    ]
    ids = json.loads(paths.split_query_ids("holdout_q").read_text())
    assert ids == [q.qid for q in combined]
    matrix = np.load(paths.split_query_embeddings("holdout_q", encoder))
    assert np.array_equal(matrix, np.concatenate([embeddings["holdout"], embeddings["holdout2"]]))


def test_holdout3_is_the_61st_to_80th_questions_of_the_same_permutation_and_overlaps_no_other_split(
    tmp_path: Path,
) -> None:
    """d0009 B3_inbox_context_live：holdout3 は holdout・holdout2 の続き（添字 60〜79）で，既存のファイルを変えず，qid が重ならない．"""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from atrium.benchmarks import load_questions
    from atrium.config import AtriumConfig, load_config
    from atrium.data_enronqa import (
        HOLDOUT3_GOLD_FILE,
        QUESTION_FILES,
        read_gold,
        write_holdout_files,
        write_questions_files,
    )
    from tests.conftest import REPO_ROOT

    cfg: AtriumConfig = load_config(REPO_ROOT / "config.yaml")
    enron = cfg.data.require_enronqa().model_copy(update={"sources": ["a", "b"]})
    cfg = cfg.model_copy(update={"data": cfg.data.model_copy(update={"enronqa": enron})})
    paths = dataset_paths(tmp_path, "enronqa")
    raw = paths.root / "raw" / "data"
    raw.mkdir(parents=True)
    counts = {"a": 70, "b": 25}
    rows = [(inbox, i) for inbox, n in counts.items() for i in range(n)]
    table = pa.table(
        {
            "email": [
                f"Subject: s{inbox}{i}\n====\nunique body {inbox} {i} word{i}x{inbox}"
                for inbox, i in rows
            ],
            "path": [f"{inbox}/inbox/{i}." for inbox, i in rows],
            "user": [inbox for inbox, _ in rows],
            "questions": [[f"question {inbox} {i}"] for inbox, i in rows],
            "gold_answers": [[f"answer {i}"] for _, i in rows],
            "alternate_answers": [[["alt"]] for _ in rows],
            "incorrect_answers": [[["wrong"]] for _ in rows],
        }
    )
    for split in ("train", "dev", "test"):
        pq.write_table(table, raw / f"{split}-00000-of-00001.parquet")
    write_questions_files(cfg, paths)
    bench = paths.questions.parent
    for split in ("holdout", "holdout2"):
        write_holdout_files(cfg, paths, split)
    names = (
        "questions.jsonl",
        "dev_questions.jsonl",
        "holdout_questions.jsonl",
        "holdout2_questions.jsonl",
    )
    before = {name: (bench / name).read_bytes() for name in (*names, "gold.jsonl")}

    write_holdout_files(cfg, paths, "holdout3")

    assert {name: (bench / name).read_bytes() for name in before} == before
    holdout3_q = load_questions(bench / QUESTION_FILES["holdout3"])
    assert all(q.qid.startswith("enronqa/holdout3/") for q in holdout3_q)
    other = {q.qid for name in names for q in load_questions(bench / name)}
    assert not {q.qid for q in holdout3_q} & other
    # a は 70 問から 60 問の後の 10 問，b は 25 問なので 60 問以降が無く 0 問
    assert [sum(q.bank == inbox for q in holdout3_q) for inbox in ("a", "b")] == [10, 0]
    rng = np.random.default_rng(cfg.experiment.seed)
    order_a = [int(i) for i in rng.permutation(counts["a"])]
    got_a = {g["path"] for g in read_gold(paths).values() if g["split"] == "holdout3"}
    assert got_a == {f"a/inbox/{i}." for i in order_a[60:80]}
    assert (bench / HOLDOUT3_GOLD_FILE).exists()


def test_holdout4_is_the_81st_to_100th_questions_of_the_same_permutation_and_overlaps_no_other_split(
    tmp_path: Path,
) -> None:
    """d0010 A2：holdout4 は holdout3 の続き（添字 80〜99）で，既存のファイルを変えず，qid が重ならない．"""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from atrium.benchmarks import load_questions
    from atrium.config import AtriumConfig, load_config
    from atrium.data_enronqa import (
        HOLDOUT4_GOLD_FILE,
        QUESTION_FILES,
        read_gold,
        write_holdout_files,
        write_questions_files,
    )
    from tests.conftest import REPO_ROOT

    cfg: AtriumConfig = load_config(REPO_ROOT / "config.yaml")
    enron = cfg.data.require_enronqa().model_copy(update={"sources": ["a", "b"]})
    cfg = cfg.model_copy(update={"data": cfg.data.model_copy(update={"enronqa": enron})})
    paths = dataset_paths(tmp_path, "enronqa")
    raw = paths.root / "raw" / "data"
    raw.mkdir(parents=True)
    counts = {"a": 110, "b": 25}
    rows = [(inbox, i) for inbox, n in counts.items() for i in range(n)]
    table = pa.table(
        {
            "email": [
                f"Subject: s{inbox}{i}\n====\nunique body {inbox} {i} word{i}x{inbox}"
                for inbox, i in rows
            ],
            "path": [f"{inbox}/inbox/{i}." for inbox, i in rows],
            "user": [inbox for inbox, _ in rows],
            "questions": [[f"question {inbox} {i}"] for inbox, i in rows],
            "gold_answers": [[f"answer {i}"] for _, i in rows],
            "alternate_answers": [[["alt"]] for _ in rows],
            "incorrect_answers": [[["wrong"]] for _ in rows],
        }
    )
    for split in ("train", "dev", "test"):
        pq.write_table(table, raw / f"{split}-00000-of-00001.parquet")
    write_questions_files(cfg, paths)
    bench = paths.questions.parent
    for split in ("holdout", "holdout2", "holdout3"):
        write_holdout_files(cfg, paths, split)
    names = (
        "questions.jsonl",
        "dev_questions.jsonl",
        "holdout_questions.jsonl",
        "holdout2_questions.jsonl",
        "holdout3_questions.jsonl",
    )
    before = {name: (bench / name).read_bytes() for name in (*names, "gold.jsonl")}

    write_holdout_files(cfg, paths, "holdout4")

    assert {name: (bench / name).read_bytes() for name in before} == before
    holdout4_q = load_questions(bench / QUESTION_FILES["holdout4"])
    assert all(q.qid.startswith("enronqa/holdout4/") for q in holdout4_q)
    other = {q.qid for name in names for q in load_questions(bench / name)}
    assert not {q.qid for q in holdout4_q} & other
    # a は 110 問から 80 問の後の 20 問，b は 25 問なので 80 問以降が無く 0 問
    assert [sum(q.bank == inbox for q in holdout4_q) for inbox in ("a", "b")] == [20, 0]
    rng = np.random.default_rng(cfg.experiment.seed)
    order_a = [int(i) for i in rng.permutation(counts["a"])]
    got_a = {g["path"] for g in read_gold(paths).values() if g["split"] == "holdout4"}
    assert got_a == {f"a/inbox/{i}." for i in order_a[80:100]}
    assert (bench / HOLDOUT4_GOLD_FILE).exists()


def _write_dup_raw(tmp_path: Path) -> tuple[atrium_config.AtriumConfig, DatasetPaths]:
    """a の 30 通のうち 0〜24 番目は b の同じ本文のメールと重なる（b は 25 通すべてが a と重なる）．c は重ならない 25 通．"""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from atrium.config import load_config
    from atrium.data_enronqa import HEADER_SEPARATOR
    from tests.conftest import REPO_ROOT

    cfg = load_config(REPO_ROOT / "config.yaml")
    enron = cfg.data.require_enronqa().model_copy(update={"sources": ["a", "b", "c"]})
    cfg = cfg.model_copy(update={"data": cfg.data.model_copy(update={"enronqa": enron})})
    paths = dataset_paths(tmp_path, "enronqa")
    raw = paths.root / "raw" / "data"
    raw.mkdir(parents=True)
    counts = {"a": 30, "b": 25, "c": 25}
    rows = [(inbox, i) for inbox, n in counts.items() for i in range(n)]

    def body(inbox: str, i: int) -> str:
        shared = inbox in ("a", "b") and i < 25
        key = f"shared{i}" if shared else f"own{inbox}{i}"
        return " ".join(f"{key}word{k}" for k in range(12))

    table = pa.table(
        {
            "email": [
                f"Subject: s{inbox}{i}\n{HEADER_SEPARATOR}\n{body(inbox, i)}" for inbox, i in rows
            ],
            "path": [f"{inbox}/inbox/{i}." for inbox, i in rows],
            "user": [inbox for inbox, _ in rows],
            "questions": [[f"question {inbox} {i}", f"second {inbox} {i}"] for inbox, i in rows],
            "gold_answers": [["answer", "answer2"] for _ in rows],
            "alternate_answers": [[["alt"], ["alt"]] for _ in rows],
            "incorrect_answers": [[["wrong"], ["wrong"]] for _ in rows],
        }
    )
    for split in ("train", "dev", "test"):
        pq.write_table(table, raw / f"{split}-00000-of-00001.parquet")
    return cfg, paths


def test_dup_evidence_takes_at_most_20_questions_per_inbox_only_from_excluded_emails_and_is_reproducible(
    tmp_path: Path,
) -> None:
    """d0010 C1：dup_evidence は除外のメールの test の質問だけから受信箱ごとに最大 20 問を取り，既存のファイルを変えず，再実行で同じ結果になる．"""
    pytest.importorskip("pyarrow")
    from atrium.benchmarks import load_questions
    from atrium.data_enronqa import (
        DUP_EVIDENCE_GOLD_FILE,
        DUP_EVIDENCE_PER_INBOX,
        QUESTION_FILES,
        read_gold,
        write_dup_evidence_files,
        write_questions_files,
    )

    cfg, paths = _write_dup_raw(tmp_path)
    write_questions_files(cfg, paths)
    bench = paths.questions.parent
    before = {name: (bench / name).read_bytes() for name in ("questions.jsonl", "gold.jsonl")}

    write_dup_evidence_files(cfg, paths)

    assert {name: (bench / name).read_bytes() for name in before} == before
    dup_q = load_questions(bench / QUESTION_FILES["dup_evidence"])
    assert all(q.qid.startswith("enronqa/dup_evidence/") for q in dup_q)
    # a・b は除外のメール 25 通 × 2 問 = 50 問から 20 問，c は除外のメールが無いので 0 問
    assert [sum(q.bank == inbox for q in dup_q) for inbox in ("a", "b", "c")] == [
        DUP_EVIDENCE_PER_INBOX,
        DUP_EVIDENCE_PER_INBOX,
        0,
    ]
    gold = read_gold(paths)
    dup_gold = [g for g in gold.values() if g["split"] == "dup_evidence"]
    assert all(int(g["path"].rsplit("/", 1)[1].rstrip(".")) < 25 for g in dup_gold)
    test_paths = {g["path"] for g in gold.values() if g["split"] == "test"}
    assert not {g["path"] for g in dup_gold} & test_paths
    assert not {q.qid for q in dup_q} & {q.qid for q in load_questions(bench / "questions.jsonl")}

    first = (bench / DUP_EVIDENCE_GOLD_FILE).read_bytes()
    (bench / DUP_EVIDENCE_GOLD_FILE).unlink()
    write_dup_evidence_files(cfg, paths)
    assert (bench / DUP_EVIDENCE_GOLD_FILE).read_bytes() == first


def test_dup_evidence_holders_exclude_the_own_inbox_and_keep_same_inbox_copies_separately(
    tmp_path: Path,
) -> None:
    """d0010 C1：D(q) は bank 以外の受信箱の写しの持ち主．同じ受信箱の写しは D(q) に入れず，E(q) には入る．閾値 0.9 の境目の写しは入り，0.8 は入らない．"""
    from atrium.data_enronqa import HEADER_SEPARATOR, Email, dup_evidence_holders

    words = [f"w{i:02d}" for i in range(10)]

    def mail(path: str, inbox: str, ws: list[str]) -> Email:
        return Email(
            path=path, inbox=inbox, subject="s", text=f"h\n{HEADER_SEPARATOR}\n" + " ".join(ws)
        )

    emails = [
        mail("a/g", "a", words),
        mail("b/same", "b", words),
        mail("c/boundary", "c", words[:9]),
        mail("d/below", "d", words[:8]),
        mail("a/own_copy", "a", words),
    ]
    gold = [{"qid": "q1", "inbox": "a", "path": "a/g"}]

    out = dup_evidence_holders(emails, gold, 0.9, 12)["q1"]

    assert out["holders"] == ["b", "c"]
    assert [c["path"] for c in out["same_inbox_copies"]] == ["a/own_copy"]
    assert out["evidence_paths"] == ["a/g", "b/same", "c/boundary", "a/own_copy"]
    assert all("text" not in c for c in out["cross_inbox_copies"])


def test_holdout5_is_the_101st_to_120th_questions_of_the_same_permutation_and_overlaps_no_other_split(
    tmp_path: Path,
) -> None:
    """Iteration 74：holdout5 は holdout4 の続き（添字 100〜119）で，既存のファイルを変えず，qid が重ならない．"""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from atrium.benchmarks import load_questions
    from atrium.config import AtriumConfig, load_config
    from atrium.data_enronqa import (
        HOLDOUT5_GOLD_FILE,
        QUESTION_FILES,
        read_gold,
        write_holdout_files,
        write_questions_files,
    )
    from tests.conftest import REPO_ROOT

    cfg: AtriumConfig = load_config(REPO_ROOT / "config.yaml")
    enron = cfg.data.require_enronqa().model_copy(update={"sources": ["a", "b"]})
    cfg = cfg.model_copy(update={"data": cfg.data.model_copy(update={"enronqa": enron})})
    paths = dataset_paths(tmp_path, "enronqa")
    raw = paths.root / "raw" / "data"
    raw.mkdir(parents=True)
    counts = {"a": 130, "b": 25}
    rows = [(inbox, i) for inbox, n in counts.items() for i in range(n)]
    table = pa.table(
        {
            "email": [
                f"Subject: s{inbox}{i}\n====\nunique body {inbox} {i} word{i}x{inbox}"
                for inbox, i in rows
            ],
            "path": [f"{inbox}/inbox/{i}." for inbox, i in rows],
            "user": [inbox for inbox, _ in rows],
            "questions": [[f"question {inbox} {i}"] for inbox, i in rows],
            "gold_answers": [[f"answer {i}"] for _, i in rows],
            "alternate_answers": [[["alt"]] for _ in rows],
            "incorrect_answers": [[["wrong"]] for _ in rows],
        }
    )
    for split in ("train", "dev", "test"):
        pq.write_table(table, raw / f"{split}-00000-of-00001.parquet")
    write_questions_files(cfg, paths)
    bench = paths.questions.parent
    for split in ("holdout", "holdout2", "holdout3", "holdout4"):
        write_holdout_files(cfg, paths, split)
    names = (
        "questions.jsonl",
        "dev_questions.jsonl",
        "holdout_questions.jsonl",
        "holdout2_questions.jsonl",
        "holdout3_questions.jsonl",
        "holdout4_questions.jsonl",
    )
    before = {name: (bench / name).read_bytes() for name in (*names, "gold.jsonl")}

    write_holdout_files(cfg, paths, "holdout5")

    assert {name: (bench / name).read_bytes() for name in before} == before
    holdout5_q = load_questions(bench / QUESTION_FILES["holdout5"])
    assert all(q.qid.startswith("enronqa/holdout5/") for q in holdout5_q)
    other = {q.qid for name in names for q in load_questions(bench / name)}
    assert not {q.qid for q in holdout5_q} & other
    # a は 130 問から 100 問の後の 20 問，b は 25 問なので 100 問以降が無く 0 問
    assert [sum(q.bank == inbox for q in holdout5_q) for inbox in ("a", "b")] == [20, 0]
    rng = np.random.default_rng(cfg.experiment.seed)
    order_a = [int(i) for i in rng.permutation(counts["a"])]
    got_a = {g["path"] for g in read_gold(paths).values() if g["split"] == "holdout5"}
    assert got_a == {f"a/inbox/{i}." for i in order_a[100:120]}
    assert (bench / HOLDOUT5_GOLD_FILE).exists()
