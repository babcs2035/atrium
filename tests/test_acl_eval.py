"""d0010 F1 の評価（atrium.acl_eval・atrium.acl_replay）の，メールの本文・実機を使わない純粋な部分の単体テスト．"""

from __future__ import annotations

import numpy as np

from atrium.acl import Viewer
from atrium.acl_eval import AclWorld, build_roles, gate_acl, live_roles_table, roles_of, viewer_json
from atrium.acl_replay import context_key, restricted_features
from atrium.arrays import BoolArray, F32Array
from atrium.hybrid import Bm25Index
from atrium.inbox_context_eval import InboxView
from atrium.routing.advert import tokenize

DEPTH = 10


def make_world() -> AclWorld:
    """持ち主 a・b・c の 3 受信箱（各 2 通）．a の 2 通目だけ c のアドレスが見出しにある．"""
    names = ["a", "b", "c"]
    doc_ids = {n: [f"{n}/inbox/1.", f"{n}/inbox/2."] for n in names}
    acls = {
        "a": [frozenset({"a@x.com"}), frozenset({"a@x.com", "c@x.com"})],
        "b": [frozenset({"b@x.com"}), frozenset({"b@x.com"})],
        "c": [frozenset({"c@x.com"}), frozenset({"c@x.com"})],
    }
    order = [d for n in names for d in doc_ids[n]]
    acl_of_doc = {d: acls[n][i] for n in names for i, d in enumerate(doc_ids[n])}
    inbox_span = {"a": (0, 2), "b": (2, 4), "c": (4, 6)}
    docs_of_address: dict[str, BoolArray] = {}
    for address in ("a@x.com", "b@x.com", "c@x.com"):
        docs_of_address[address] = np.array([address in acl_of_doc[d] for d in order], dtype=bool)
    return AclWorld(
        names=names,
        doc_ids=doc_ids,
        acls=acls,
        addresses={n: frozenset({f"{n}@x.com"}) for n in names},
        acl_of_doc=acl_of_doc,
        order=order,
        inbox_span=inbox_span,
        docs_of_address=docs_of_address,
    )


def test_view_mask_covers_own_inbox_and_docs_listing_viewer_address() -> None:
    """V(q) は自分の受信箱の全メールに，見出しに自分のアドレスがあるメールを足したもの（A2）．"""
    world = make_world()
    mask = world.view_mask(world.viewer_of("c"))
    assert [d for d, m in zip(world.order, mask, strict=True) if m] == [
        "a/inbox/2.",
        "c/inbox/1.",
        "c/inbox/2.",
    ]
    assert world.in_view(world.viewer_of("c"), "a/inbox/2.")
    assert not world.in_view(world.viewer_of("c"), "a/inbox/1.")


def test_gate_acl_reports_owner_without_address() -> None:
    """アドレスを持たない持ち主は，持つ持ち主の数に数えず，一覧に出る．"""
    world = make_world()
    world = AclWorld(**{**world.__dict__, "addresses": {**world.addresses, "b": frozenset()}})
    gate = gate_acl(world, n_perm_questions=3)
    assert gate["n_owners_with_address"] == 2
    assert gate["owners_without_address"] == ["b"]
    assert gate["h_f1_judged"] is False


def test_build_roles_perm_viewer_holds_gold_address_and_is_not_gold_owner() -> None:
    """R_perm は正解のメールの見出しに自分のアドレスがあり，正解の受信箱の持ち主でない．R_none は見出しに無い持ち主．"""
    world = make_world()
    gold = {"q1": {"path": "a/inbox/2.", "inbox": "a"}, "q2": {"path": "b/inbox/1.", "inbox": "b"}}
    roles = build_roles(world, gold, ["q1", "q2"], seed=51)
    assert roles["perm"]["q1"]["viewer_inbox"] == "c"
    assert "q2" not in roles["perm"]
    assert roles["none"]["q1"]["viewer_inbox"] == "b"
    assert roles["none"]["q2"]["viewer_inbox"] in {"a", "c"}
    assert roles["live"]["perm"] == ["q1"]
    assert build_roles(world, gold, ["q1", "q2"], seed=51) == roles


def test_live_roles_table_merges_perm_and_live_none_questions() -> None:
    """実機の質問者の表は R_perm の全問と，選んだ R_none の問を 1 つの質問 ID の表にする．"""
    doc = {
        "perm": {"q1": viewer_json(Viewer("c", frozenset({"c@x.com"})))},
        "none": {"q2": viewer_json(Viewer("b", frozenset({"b@x.com"})))},
        "live": {"perm": ["q1"], "none": ["q2"]},
    }
    table = live_roles_table(doc)
    assert set(table) == {"q1", "q2"}
    assert roles_of(doc, "perm")["q1"] == Viewer("c", frozenset({"c@x.com"}))


def make_view() -> InboxView:
    """4 通の受信箱（埋め込みは 1 次元に近い値）．"""
    texts = ["gas pipeline", "gas price", "lunch menu", "gas lunch"]
    emb: F32Array = np.array([[1.0, 0.0], [0.8, 0.2], [0.0, 1.0], [0.5, 0.5]], dtype=np.float32)
    paths = [f"x/inbox/{i}." for i in range(4)]
    return InboxView(
        paths=paths,
        titles=[f"t{i}" for i in range(4)],
        contents=texts,
        emb=emb,
        bm25=Bm25Index(tokenize(t) for t in texts),
        row_of={p: i for i, p in enumerate(paths)},
    )


def test_restricted_features_never_returns_rows_outside_allowed() -> None:
    """allowed の外の行は，文脈にも top_score にも入らない（G-F の根拠）．"""
    view = make_view()
    query = np.array([1.0, 0.0], dtype=np.float32)
    allowed = np.array([False, True, True, False])
    features = restricted_features(view, query, "gas", allowed, 5, DEPTH)
    assert set(features["context_doc_ids"]) <= {"x/inbox/1.", "x/inbox/2."}
    assert features["top_score"] == float(view.emb[1] @ query)


def test_restricted_features_without_filter_equals_all_true_mask() -> None:
    """絞らない（None）と全て True の印は同じ文脈になる（G0 の前提）．"""
    view = make_view()
    query = np.array([1.0, 0.0], dtype=np.float32)
    free = restricted_features(view, query, "gas", None, 3, DEPTH)
    masked = restricted_features(view, query, "gas", np.ones(4, dtype=bool), 3, DEPTH)
    assert free["context_doc_ids"] == masked["context_doc_ids"]
    assert free["rrf_max"] == masked["rrf_max"]


def test_restricted_features_with_no_visible_row_is_empty() -> None:
    """見てよい行が無い受信箱の文脈は空．"""
    view = make_view()
    query = np.array([1.0, 0.0], dtype=np.float32)
    features = restricted_features(view, query, "gas", np.zeros(4, dtype=bool), 3, DEPTH)
    assert features["context_doc_ids"] == []
    assert features["top_score"] is None


def test_context_key_distinguishes_context_order_and_content() -> None:
    """候補の和のキーは（質問，受信箱，文脈の文書 ID の列）．列が違えば別の候補．"""
    a = {"qid": "q", "source": "s", "context_doc_ids": ["d1", "d2"]}
    b = {"qid": "q", "source": "s", "context_doc_ids": ["d2", "d1"]}
    assert context_key(a) != context_key(b)
    assert context_key(a) == context_key({**a, "uid": 7})
