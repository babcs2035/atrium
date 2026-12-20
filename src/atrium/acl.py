"""メールの閲覧権限（d0010 F1．Iteration 51）：見出しの送信者・受信者を権限とみなす規則 A0〜A2 の実装（ノード・質問者・オフライン評価が共有する）．

規則は journal の Iteration 51 の事前登録と同じで，結果を見て変えない．
- A0：メール d の閲覧を許すアドレスの集合 ACL(d) ＝ 見出し（区切り線より前）の `Sender:`・`Recipients:` の行の全アドレス
  （正規表現 `[\\w.+'-]+@[\\w.-]+`，小文字にし，両端の引用符 `'` と末尾の `.` を除く）．本文の中の転送の見出し（`To:`・`cc:`）は使わない．
- A1：持ち主 o のアドレスの集合 addr(o) ＝ o の受信箱のメールの ACL に現れる @enron.com のアドレスのうち，@ より前を `.`・`_`・`'`・`+`・`-` で
  区切った語に o の姓（受信箱の名前の `-` より前）と同じ語を含み，o の受信箱のメールの 5% 以上に現れるもの．2 人以上の持ち主に割り当たった
  アドレスは誰にも割り当てない．addr(o) が空の持ち主は自分の受信箱だけが見える．
- A2：質問者 q が見てよいメール V(q) ＝ q の受信箱の全メール ∪ {d : addr(q) ∩ ACL(d) ≠ ∅}．
限界：転送・共有・同報の宛先の展開・Bcc・秘書による代理は表せない．

使い方：ノードは起動時にシャードの各メールの `acl_of(content)` を作り，要求の viewer_inbox・viewer_addresses から `visible_rows` で見てよい行を求める．
オフライン評価（`atrium.acl_eval`）は `build_address_table` で addr(o) を作る．ルーティングの信号には権限を使わない．
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from atrium.arrays import BoolArray
from atrium.data_enronqa import HEADER_SEPARATOR

ADDRESS_PATTERN = re.compile(r"[\w.+'-]+@[\w.-]+")
ACL_HEADER_PREFIXES = ("Sender:", "Recipients:")
# A1：持ち主のアドレスとみなす，自分の受信箱のメールに現れる割合の下限・ドメイン・名前の区切り
OWNER_ADDRESS_MIN_SHARE = 0.05
OWNER_ADDRESS_DOMAIN = "enron.com"
LOCAL_PART_SEPARATORS = re.compile(r"[._'+-]+")
# 見てよいメールが 1 通も無く，最終回答を固定の文にするときの文（UNKNOWN の字句で「わからない」と判定される）
NO_ACCESS_ANSWER = "UNKNOWN"
# 要求の viewer の欄の名前（要求の本文に acl_filter=none のときは含めない欄）
VIEWER_FIELDS: set[str] = {"viewer_inbox", "viewer_addresses"}


def normalize_address(raw: str) -> str:
    """アドレスを小文字にし，末尾の `.` を除く（A0）．

    見出しの `Recipients:` は Python の list の表記（`['a@x.com', 'b@x.com']`）なので，正規表現が先頭に拾う引用符 `'` も除く
    （事前登録の正規表現は `'` を名前の文字として許すため．除かないと受信者のアドレスが送信者のアドレスと一致しない）．
    """
    return raw.lower().strip("'").rstrip(".")


def acl_of(content: str) -> frozenset[str]:
    """メールの本文（chunk の `content`）の見出しから ACL(d) を求める（区切り線が無ければ見出し無しとして空）．"""
    header, separator, _ = content.partition(HEADER_SEPARATOR)
    if not separator:
        return frozenset()
    addresses: set[str] = set()
    for line in header.splitlines():
        if line.startswith(ACL_HEADER_PREFIXES):
            addresses.update(normalize_address(a) for a in ADDRESS_PATTERN.findall(line))
    return frozenset(addresses)


def inbox_surname(inbox: str) -> str:
    """受信箱の名前（`lay-k`）の `-` より前（姓）を小文字で返す（`header_eval.owner_surname` と同じ）．"""
    return inbox.split("-", 1)[0].lower()


def local_part_words(address: str) -> frozenset[str]:
    """アドレスの @ より前を `.`・`_`・`'`・`+`・`-` で区切った語の集合．"""
    return frozenset(w for w in LOCAL_PART_SEPARATORS.split(address.partition("@")[0]) if w)


def build_address_table(
    acls_by_inbox: Mapping[str, Sequence[frozenset[str]]],
) -> dict[str, frozenset[str]]:
    """A1：持ち主（受信箱の名前）→ addr(o)．全ての受信箱について作り，addr が空の持ち主も空集合で含める．"""
    qualified: dict[str, set[str]] = {}
    for inbox, acls in acls_by_inbox.items():
        surname = inbox_surname(inbox)
        counts: Counter[str] = Counter(a for acl in acls for a in acl)
        qualified[inbox] = {
            address
            for address, n in counts.items()
            if address.endswith("@" + OWNER_ADDRESS_DOMAIN)
            and surname in local_part_words(address)
            and n >= OWNER_ADDRESS_MIN_SHARE * len(acls)
        }
    owners_of: Counter[str] = Counter(a for addresses in qualified.values() for a in addresses)
    return {
        inbox: frozenset(a for a in addresses if owners_of[a] == 1)
        for inbox, addresses in qualified.items()
    }


@dataclass(frozen=True)
class Viewer:
    """質問者の権限（A2）：質問者の受信箱と，その持ち主のアドレスの集合 addr(q)（認証済みと仮定する）．"""

    inbox: str
    addresses: frozenset[str]


def visible_rows(viewer: Viewer, doc_inbox: str, acls: Sequence[frozenset[str]]) -> BoolArray:
    """受信箱 doc_inbox の各メール（acls と同じ並び）が，質問者に見てよいか（A2）．自分の受信箱は全て見える．"""
    if viewer.inbox == doc_inbox:
        return np.ones(len(acls), dtype=bool)
    return np.fromiter(
        (not viewer.addresses.isdisjoint(acl) for acl in acls), dtype=bool, count=len(acls)
    )


def load_roles(path: Path) -> dict[str, Viewer]:
    """質問者の表（`{"<質問 ID>": {"viewer_inbox": …, "viewer_addresses": […]}}`）を質問 ID → Viewer に読む（実機の質問者が使う）．"""
    doc: dict[str, dict[str, str | list[str]]] = json.loads(path.read_text(encoding="utf-8"))
    return {
        qid: Viewer(str(role["viewer_inbox"]), frozenset(role["viewer_addresses"]))
        for qid, role in doc.items()
    }
