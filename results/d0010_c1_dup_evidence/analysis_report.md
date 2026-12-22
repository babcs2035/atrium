# d0010 C1 duplicated_evidence（Iteration 60）：根拠が別の受信箱にもある問（HD）の記述

- **この集合の問は「根拠のメールとほぼ同じメール（Jaccard >= 0.9）が別の受信箱にもある」問であり，複数の持ち主にまたがる情報の統合を要する質問ではない（根拠の重複である）**
- HD の問：1744．P-rrf の V2 と C* の全実行で成功し判定の付いた問：1744．判定は置かない（記述）．
- ゲート：{"G-DSET": true, "G-HD-N": true, "G-DISJ": true, "G-HOLD": true, "G0_P": true, "G0_C": true, "G3": true, "G-QID": true, "H3_reference_values": true}

## 1. 持ち主の特定（P-rrf．3 回の平均）

- hit@3_any（bank か D(q) の受信箱が候補に入る）：0.9214（実行ごと [0.9214449541284404, 0.9214449541284404, 0.9214449541284404]）
- hit@3_label（bank が候補に入る．H3 は 0.9407）：0.8050
- 候補に入った根拠の持ち主の数の分布（0・1・2・3）：0.0786・0.1818・0.6732・0.0665

| \|D(q)\| | 問 | hit@3_any | hit@3_label |
|---|---|---|---|
| 1 | 1477 | 0.9262 | 0.8389 |
| 2 | 160 | 0.8750 | 0.6937 |
| 3_or_more | 107 | 0.9252 | 0.5047 |

## 2. V2 が選んだ候補の区分

| 区分 | 割合 | 正答率 |
|---|---|---|
| bank | 0.4516 | 0.8853 |
| other_holder | 0.3498 | 0.8350 |
| outside | 0.1986 | 0.5332 |
| none | 0.0000 | — |

## 3. 根拠の取得

- P：全候補の文脈（15 通）に E(q) の要素が入る割合 0.8790，選んだ候補の文脈（5 通）に入る割合 0.7676
- C*：上位 5 通に E(q) の要素が入る割合 0.8549（入った数 0・1・2 以上：0.1451・0.0734・0.7815）

## 4. 正答率

- P（V2）0.7978，C* 0.7896，差 +0.0082
- 区間 1（2 段のブートストラップ）[-0.0105, +0.0268]，区間 2（解析的）[-0.0104, +0.0269]（df = 4.31e+56 が上限を超えるので t を Z_975 に置き換えた（浮動小数点の残りによる桁あふれの回避））
- 3 回の多数決の McNemar（b = P だけ正解，c = C* だけ正解）：145/131，p = 0.4340
- R3′ − C*：-0.0231 [-0.0426, -0.0032]（問 1744）

## 5. 併記（採用の判定ではない）

```
{
 "truthfulness_score": {
  "lambda": 1.0,
  "P_V2": {
   "correct": 0.797782874617737,
   "dont_know": 0.010321100917431193,
   "fabricated": 0.19189602446483178,
   "fabricated_upper": 0.19189602446483178,
   "fabricated_lexmax": 0.202217125382263,
   "abstain_unparsed": 0.0,
   "unjudged": 0.0,
   "score": 0.6058868501529052,
   "score_upper": 0.6058868501529052,
   "score_floor": 0.595565749235474
  },
  "C_star": {
   "correct": 0.7895642201834864,
   "dont_know": 0.01261467889908257,
   "fabricated": 0.1978211009174312,
   "fabricated_upper": 0.1978211009174312,
   "fabricated_lexmax": 0.21043577981651376,
   "abstain_unparsed": 0.0,
   "unjudged": 0.0,
   "score": 0.591743119266055,
   "score_upper": 0.591743119266055,
   "score_floor": 0.5791284403669725
  },
  "score_diff_P_minus_C": {
   "diff": 0.01414373088685017,
   "bootstrap_two_stage_ci95": [
    -0.02236238532110092,
    0.05026758409785932
   ]
  }
 },
 "exposure": {
  "P_rrf": {
   "total_docs": 73772,
   "runs": {
    "d0010_c1_dup_p_rrf_r1": {
     "E_any_requester": 0.19404381065987095,
     "docs_to_delegates_unique": 9509,
     "share_to_delegates": 0.1288971425473079
    },
    "d0010_c1_dup_p_rrf_r2": {
     "E_any_requester": 0.19404381065987095,
     "docs_to_delegates_unique": 9509,
     "share_to_delegates": 0.1288971425473079
    },
    "d0010_c1_dup_p_rrf_r3": {
     "E_any_requester": 0.19404381065987095,
     "docs_to_delegates_unique": 9509,
     "share_to_delegates": 0.1288971425473079
    }
   }
  },
  "central_C_star": {
   "E_any_collected_at_requester": 1.0,
   "docs_sent_to_generator_per_question_median": 5.0,
   "unique_docs_in_contexts": 5057
  }
 }
}
```

## 6. H3 との比べる値（記述）

```
{
 "H3_reference": {
  "n_questions": 2683,
  "n_questions_same_inboxes": 2563,
  "delta_all": -0.012548142626413222,
  "hit_at_3_label_all": 0.9407379798732762,
  "delta_same_inboxes": -0.015346599037586162,
  "hit_at_3_label_same_inboxes": 0.9403043308622708
 },
 "HD_minus_H3_same_inboxes": {
  "P_minus_C_star": {
   "question_unit": {
    "difference": 0.023565253471836925,
    "ci95": [
     -0.000688753876322781,
     0.04778583890843703
    ],
    "n_a": 1744,
    "n_other": 2563,
    "bootstrap": {
     "samples": 10000,
     "seed": 12,
     "paired": false,
     "stratified": true
    }
   },
   "inbox_unit": {
    "difference": 0.023565253471836925,
    "ci95": [
     -0.001858413487930059,
     0.04880831899924826
    ],
    "contains_zero": true,
    "n_inboxes_a": 141,
    "n_inboxes_b": 132,
    "bootstrap": {
     "samples": 10000,
     "seed": 12,
     "unit": "inbox",
     "paired": false
    }
   }
  },
  "hit_at_3_label": {
   "question_unit": {
    "difference": -0.1352584593026378,
    "ci95": [
     -0.15649793215555158,
     -0.11408337308092939
    ],
    "n_a": 1744,
    "n_other": 2563,
    "bootstrap": {
     "samples": 10000,
     "seed": 12,
     "paired": false,
     "stratified": true
    }
   },
   "inbox_unit": {
    "difference": -0.1352584593026378,
    "ci95": [
     -0.16148752220145338,
     -0.10934675830327763
    ],
    "contains_zero": false,
    "n_inboxes_a": 141,
    "n_inboxes_b": 132,
    "bootstrap": {
     "samples": 10000,
     "seed": 12,
     "unit": "inbox",
     "paired": false
    }
   }
  }
 },
 "note": "記述（判定しない）．質問集合・採点の時点が違う．区間が 0 を含むかだけを見る"
}
```

## ゲートと G-DRIFT

```
{
 "gates": {
  "G-DSET": {
   "n_sdup_paths": 2250,
   "n_eq0_paths": 2250,
   "n_intersection": 2250,
   "jaccard": 1.0,
   "pass": true
  },
  "G-HD-N": {
   "n_sdup_test_questions": 2722,
   "n_sdup_test_questions_eq0": 2722,
   "n_hd_questions": 1744,
   "n_hd_inboxes": 141,
   "max_per_inbox": 20,
   "n_inboxes_at_cap": 45,
   "pass": true
  },
  "G-DISJ": {
   "n_other_questions": 22752,
   "n_other_gold": 22752,
   "n_qid_overlap": 0,
   "n_path_overlap": 0,
   "hd_paths_all_in_sdup": true,
   "pass": true
  },
  "G-HOLD": {
   "n_questions": 1744,
   "n_questions_without_holder": 0,
   "holder_count_distribution_capped_at_3": {
    "1": 1477,
    "2": 160,
    "3": 107
   },
   "n_questions_with_same_inbox_copy": 182,
   "pass": true
  },
  "G0_P": {
   "base": "d0010_c1_dup_p_rrf_r1",
   "pairs": [
    {
     "run": "d0010_c1_dup_p_rrf_r2",
     "n_compared": 1744,
     "inbox_set_match": 1.0,
     "context_match": 1.0,
     "pass": true
    },
    {
     "run": "d0010_c1_dup_p_rrf_r3",
     "n_compared": 1744,
     "inbox_set_match": 1.0,
     "context_match": 1.0,
     "pass": true
    }
   ],
   "pass": true
  },
  "G0_C": {
   "base": "d0010_c1_dup_cstar_r1",
   "pairs": [
    {
     "run": "d0010_c1_dup_cstar_r2",
     "n_compared": 1744,
     "order_match": 1.0,
     "pass": true
    },
    {
     "run": "d0010_c1_dup_cstar_r3",
     "n_compared": 1744,
     "order_match": 1.0,
     "pass": true
    }
   ],
   "pass": true
  },
  "G3": {
   "runs": {
    "d0010_c1_dup_p_rrf_r1": {
     "n": 1744,
     "n_failed": 0,
     "share": 0.0,
     "pass": true
    },
    "d0010_c1_dup_p_rrf_r2": {
     "n": 1744,
     "n_failed": 0,
     "share": 0.0,
     "pass": true
    },
    "d0010_c1_dup_p_rrf_r3": {
     "n": 1744,
     "n_failed": 0,
     "share": 0.0,
     "pass": true
    },
    "d0010_c1_dup_cstar_r1": {
     "n": 1744,
     "n_failed": 0,
     "share": 0.0,
     "pass": true
    },
    "d0010_c1_dup_cstar_r2": {
     "n": 1744,
     "n_failed": 0,
     "share": 0.0,
     "pass": true
    },
    "d0010_c1_dup_cstar_r3": {
     "n": 1744,
     "n_failed": 0,
     "share": 0.0,
     "pass": true
    }
   },
   "pass": true
  },
  "G-QID": {
   "runs": {
    "d0010_c1_dup_p_rrf_r1": {
     "rows": 1745,
     "unique_qids": 1744
    },
    "d0010_c1_dup_p_rrf_r2": {
     "rows": 1744,
     "unique_qids": 1744
    },
    "d0010_c1_dup_p_rrf_r3": {
     "rows": 1745,
     "unique_qids": 1744
    },
    "d0010_c1_dup_cstar_r1": {
     "rows": 1744,
     "unique_qids": 1744
    },
    "d0010_c1_dup_cstar_r2": {
     "rows": 1744,
     "unique_qids": 1744
    },
    "d0010_c1_dup_cstar_r3": {
     "rows": 1745,
     "unique_qids": 1744
    }
   },
   "note": "rerun_variance.read_results は qid ごとの最後の行を採る．rows > unique_qids の run は再開で追記された行",
   "pass": true
  },
  "H3_reference_values": {
   "delta_all": -0.012548142626413222,
   "hit_at_3_label_all": 0.9407379798732762,
   "pass": true
  }
 },
 "G_DRIFT": {
  "n_questions": 200,
  "agreement": 0.97,
  "min_agreement": 0.97,
  "pass_descriptive": true,
  "disagreements": {
   "E3 False -> 今回 True": 4,
   "E3 True -> 今回 False": 2
  },
  "note": "記述．通らなければ H3 と比べる値に「採点の時点の違いを含む」と添える（止めない）"
 }
}
```

## 限界

- P-bm25 腕と oracle は流していない．P の最終回答の選択 V2 はオフラインの当てはめ（実機の選択との一致を確かめた範囲は p0007_f6_agree の 300 問だけ）．
- HD は受信箱あたり最大 20 問で，大きい受信箱の問を全ては含まない．質問集合・採点の時点が H3 と違うので，HD − H3 の差は記述だけである．
