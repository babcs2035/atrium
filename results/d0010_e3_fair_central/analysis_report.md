# d0010 E3（Iteration 48）：同じ改良を入れた中央との差（H3）

- C* = rb（dev の選択．`dev_selection.json`）
- 問の数（P-rrf V2・C* の全ての実行で成功し判定の付いた問）：2683
- Δ = 平均 acc(P-rrf の V2) − 平均 acc(C*)：-0.0125
- 区間 1（2 段の bootstrap）：[-0.0281, 0.0029]
- 区間 2（分散の分解）：[-0.0277, 0.0026]
- 判定（δ = 0.02）：{"non_inferiority": {"margin": 0.02, "bootstrap_low_above": false, "analytic_low_above": false, "verdict": "not_non_inferior"}, "superior": false, "inferior_descriptive": false, "margin": 0.02}
- 3 回の多数決の McNemar：{"b_only_p": 200, "c_only_central": 232, "p": 0.13574099247561683, "acc_p": 0.7979873276183377, "acc_c": 0.8099142750652255}

## 実行ごとの正答率

```
{
 "P_rrf_V2": [
  0.7968691762951919,
  0.7976146105106224,
  0.7979873276183377
 ],
 "P_bm25_V2": [
  0.806187103988073,
  0.8069325382035035,
  0.8069325382035035
 ],
 "P_rrf_R3p": [
  0.7871785314945956,
  0.7871785314945956,
  0.7875512486023108
 ],
 "C_star": [
  0.8102869921729408,
  0.8099142750652255,
  0.8099142750652255
 ]
}
```

## 併記

```
{
 "n_questions_all_arms": 2683,
 "P_bm25_V2_vs_C_star": {
  "delta": -0.003354453969437232,
  "bootstrap_two_stage_ci95": [
   -0.017393465026711394,
   0.0105634240278295
  ],
  "analytic_ci95": [
   -0.01736802856881268,
   0.010659120629938287
  ]
 },
 "P_rrf_R3p_vs_C_star": {
  "delta": -0.022735743570629907,
  "bootstrap_two_stage_ci95": [
   -0.03876257920238539,
   -0.00720586408249472
  ],
  "analytic_ci95": [
   -16890886.421508797,
   16890886.376037307
  ]
 },
 "P_rrf_V2_vs_C_star_same_questions": {
  "delta": -0.012548142626413128,
  "bootstrap_two_stage_ci95": [
   -0.028078022114548396,
   0.0028574978258168707
  ],
  "analytic_ci95": [
   -0.027707402849466913,
   0.0026111175966404693
  ]
 },
 "C_star_minus_C1_RRF_CE": {
  "delta": 0.009442166728786184,
  "ci95_question_only": [
   -0.004848428376195799,
   0.023853894893775623
  ]
 },
 "P_rrf_V2_minus_C1_RRF_CE_one_run": {
  "delta": -0.003105975897627035,
  "ci95_question_only": [
   -0.018635855385762207,
   0.012299664554603053
  ]
 },
 "oracle_accuracy": null,
 "oracle_invalid_reason": "labels.json に holdout3 の qid が無く，回答が空（n=0）"
}
```

- 過去の差：{"test": -0.0235, "H": -0.0098}

## 分解（P-rrf の V2．E2 の定義）

```
{
 "per_run": [
  {
   "a_owner_out": {
    "n": 159,
    "share": 0.05926202012672382,
    "p2p_accuracy": 0.3081761006289308,
    "central_accuracy": 0.5094339622641509,
    "contribution_to_diff": -0.011926947446887813
   },
   "b_owner_chosen": {
    "n": 2350,
    "share": 0.8758852031308237,
    "p2p_accuracy": 0.8442553191489361,
    "central_accuracy": 0.8354609929078014,
    "contribution_to_diff": 0.007702820226115037
   },
   "c_owner_in_not_chosen": {
    "n": 174,
    "share": 0.06485277674245248,
    "p2p_accuracy": 0.603448275862069,
    "central_accuracy": 0.7413793103448276,
    "contribution_to_diff": -0.008945210585165862
   },
   "total": {
    "n": 2683,
    "p2p_accuracy": 0.7968691762951919,
    "central_accuracy": 0.8100385141011306,
    "difference": -0.013169337805938652
   },
   "sum_of_contributions": -0.013169337805938638,
   "ratio_R": 1.5849056603773555
  },
  {
   "a_owner_out": {
    "n": 159,
    "share": 0.05926202012672382,
    "p2p_accuracy": 0.3081761006289308,
    "central_accuracy": 0.5094339622641509,
    "contribution_to_diff": -0.011926947446887813
   },
   "b_owner_chosen": {
    "n": 2349,
    "share": 0.8755124860231085,
    "p2p_accuracy": 0.8454661558109834,
    "central_accuracy": 0.8358166595714488,
    "contribution_to_diff": 0.00844825444154557
   },
   "c_owner_in_not_chosen": {
    "n": 175,
    "share": 0.06522549385016772,
    "p2p_accuracy": 0.6,
    "central_accuracy": 0.7371428571428571,
    "contribution_to_diff": -0.008945210585165857
   },
   "total": {
    "n": 2683,
    "p2p_accuracy": 0.7976146105106224,
    "central_accuracy": 0.8100385141011306,
    "difference": -0.012423903590508156
   },
   "sum_of_contributions": -0.0124239035905081,
   "ratio_R": 1.6799999999999975
  },
  {
   "a_owner_out": {
    "n": 159,
    "share": 0.05926202012672382,
    "p2p_accuracy": 0.3081761006289308,
    "central_accuracy": 0.5094339622641509,
    "contribution_to_diff": -0.011926947446887813
   },
   "b_owner_chosen": {
    "n": 2350,
    "share": 0.8758852031308237,
    "p2p_accuracy": 0.845531914893617,
    "central_accuracy": 0.8354609929078014,
    "contribution_to_diff": 0.008820971549260781
   },
   "c_owner_in_not_chosen": {
    "n": 174,
    "share": 0.06485277674245248,
    "p2p_accuracy": 0.603448275862069,
    "central_accuracy": 0.7413793103448276,
    "contribution_to_diff": -0.008945210585165862
   },
   "total": {
    "n": 2683,
    "p2p_accuracy": 0.7979873276183377,
    "central_accuracy": 0.8100385141011306,
    "difference": -0.012051186482792908
   },
   "sum_of_contributions": -0.012051186482792894,
   "ratio_R": 1.731958762886596
  }
 ],
 "mean_total_difference": -0.012548142626413239
}
```

## 露出・得点・判定不能の非対称・ゲート

```
{
 "exposure": {
  "P_rrf": {
   "total_docs": 73772,
   "runs": {
    "e3rj_p_rrf_r1": {
     "E_any_requester": 0.35901154909721844,
     "docs_to_delegates_unique": 17879,
     "share_to_delegates": 0.24235482296806377
    },
    "d0010_e3_h3_p_rrf_r2": {
     "E_any_requester": 0.35901154909721844,
     "docs_to_delegates_unique": 17879,
     "share_to_delegates": 0.24235482296806377
    },
    "d0010_e3_h3_p_rrf_r3": {
     "E_any_requester": 0.35901154909721844,
     "docs_to_delegates_unique": 17879,
     "share_to_delegates": 0.24235482296806377
    }
   }
  },
  "P_bm25": {
   "total_docs": 73772,
   "runs": {
    "e3rj_p_bm25_r1": {
     "E_any_requester": 0.34746245187876157,
     "docs_to_delegates_unique": 17239,
     "share_to_delegates": 0.2336794447757957
    },
    "d0010_e3_h3_p_bm25_r2": {
     "E_any_requester": 0.34746245187876157,
     "docs_to_delegates_unique": 17239,
     "share_to_delegates": 0.2336794447757957
    },
    "d0010_e3_h3_p_bm25_r3": {
     "E_any_requester": 0.34746245187876157,
     "docs_to_delegates_unique": 17239,
     "share_to_delegates": 0.2336794447757957
    }
   }
  },
  "central_C_star": {
   "E_any_collected_at_requester": 1.0,
   "docs_sent_to_generator_per_question_median": 5.0,
   "unique_docs_in_contexts": 11280
  }
 },
 "truthfulness_score": {
  "lambda": 1.0,
  "P_V2": {
   "correct": 0.7974903714747174,
   "dont_know": 0.021244875139768915,
   "fabricated": 0.18126475338551373,
   "fabricated_upper": 0.18126475338551373,
   "fabricated_lexmax": 0.20250962852528265,
   "abstain_unparsed": 0.0,
   "unjudged": 0.0,
   "score": 0.6162256180892036,
   "score_upper": 0.6162256180892036,
   "score_floor": 0.5949807429494347
  },
  "C_star": {
   "correct": 0.8100385141011306,
   "dont_know": 0.01428748912908436,
   "fabricated": 0.17567399676978504,
   "fabricated_upper": 0.17567399676978504,
   "fabricated_lexmax": 0.18996148589886944,
   "abstain_unparsed": 0.0,
   "unjudged": 0.0,
   "score": 0.6343645173313455,
   "score_upper": 0.6343645173313455,
   "score_floor": 0.6200770282022612
  },
  "score_diff_P_minus_C": {
   "diff": -0.018138899242141848,
   "bootstrap_two_stage_ci95": [
    -0.048080506895266495,
    0.011429991303267486
   ]
  }
 },
 "unjudged_asymmetry": {
  "p_chosen_candidate_null": {
   "e3rj_p_rrf_r1": 1,
   "d0010_e3_h3_p_rrf_r2": 1,
   "d0010_e3_h3_p_rrf_r3": 1
  },
  "central_final_null": {
   "d0010_e3_h3_cstar_r1": 1,
   "d0010_e3_h3_cstar_r2": 1,
   "d0010_e3_h3_cstar_r3": 1
  }
 },
 "gates": {
  "g0_cstar": {
   "base": "d0010_e3_h3_cstar_r1",
   "pairs": [
    {
     "run": "d0010_e3_h3_cstar_r2",
     "n_compared": 2684,
     "order_match": 1.0,
     "pass": true
    },
    {
     "run": "d0010_e3_h3_cstar_r3",
     "n_compared": 2684,
     "order_match": 1.0,
     "pass": true
    }
   ]
  },
  "g0_cstar_r1_r2": {
   "base": "d0010_e3_h3_cstar_r1",
   "pairs": [
    {
     "run": "d0010_e3_h3_cstar_r2",
     "n_compared": 2684,
     "order_match": 1.0,
     "pass": true
    }
   ]
  },
  "g0_p_bm25": {
   "base": "d0009_b3icl_h3_bm25",
   "pairs": [
    {
     "run": "d0010_e3_h3_p_bm25_r2",
     "n_compared": 2684,
     "inbox_set_match": 1.0,
     "context_match": 0.9996274217585693,
     "pass": true
    },
    {
     "run": "d0010_e3_h3_p_bm25_r3",
     "n_compared": 2684,
     "inbox_set_match": 1.0,
     "context_match": 1.0,
     "pass": true
    }
   ]
  },
  "g0_p_rrf": {
   "base": "d0009_b3icl_h3_rrf",
   "pairs": [
    {
     "run": "d0010_e3_h3_p_rrf_r2",
     "n_compared": 2684,
     "inbox_set_match": 1.0,
     "context_match": 1.0,
     "pass": true
    },
    {
     "run": "d0010_e3_h3_p_rrf_r3",
     "n_compared": 2684,
     "inbox_set_match": 1.0,
     "context_match": 1.0,
     "pass": true
    }
   ]
  },
  "g3_dev_ra": {
   "d0010_e3_dev_ra": {
    "n": 2948,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   }
  },
  "g3_dev_rb": {
   "d0010_e3_dev_rb": {
    "n": 2948,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   }
  },
  "g3_dev_rc": {
   "d0010_e3_dev_rc": {
    "n": 2948,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   }
  },
  "g3_dev_rd": {
   "d0010_e3_dev_rd": {
    "n": 2948,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   }
  },
  "g3_h3_cstar_r1": {
   "d0010_e3_h3_cstar_r1": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   }
  },
  "g3_h3_cstar_r2": {
   "d0010_e3_h3_cstar_r2": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   }
  },
  "g3_h3_cstar_r3": {
   "d0010_e3_h3_cstar_r3": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   }
  },
  "g3_h3_p": {
   "d0009_b3icl_h3_rrf": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   },
   "d0010_e3_h3_p_rrf_r2": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   },
   "d0010_e3_h3_p_rrf_r3": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   },
   "d0009_b3icl_h3_bm25": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   },
   "d0010_e3_h3_p_bm25_r2": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   },
   "d0010_e3_h3_p_bm25_r3": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   }
  },
  "g3_h3_ref_oracle": {
   "d0010_e3_h3_c1rrfce_r1": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   },
   "d0010_e3_h3_oracle_r1": {
    "n": 2684,
    "n_failed": 0,
    "share": 0.0,
    "pass": true
   }
  },
  "gctx_dev_ra": {
   "run": "d0010_e3_dev_ra",
   "rule": "ra",
   "split": "dev",
   "n_compared": 2948,
   "n_missing_offline": 0,
   "order_match": 1.0,
   "set_match": 1.0,
   "pass": true,
   "mismatched_qids": []
  },
  "gctx_dev_rb": {
   "run": "d0010_e3_dev_rb",
   "rule": "rb",
   "split": "dev",
   "n_compared": 2948,
   "n_missing_offline": 0,
   "order_match": 1.0,
   "set_match": 1.0,
   "pass": true,
   "mismatched_qids": []
  },
  "gctx_dev_rc": {
   "run": "d0010_e3_dev_rc",
   "rule": "rc",
   "split": "dev",
   "n_compared": 2948,
   "n_missing_offline": 0,
   "order_match": 0.9996607869742198,
   "set_match": 1.0,
   "pass": true,
   "mismatched_qids": [
    "enronqa/dev/15661-0"
   ]
  },
  "gctx_dev_rd": {
   "run": "d0010_e3_dev_rd",
   "rule": "rd",
   "split": "dev",
   "n_compared": 2948,
   "n_missing_offline": 0,
   "order_match": 1.0,
   "set_match": 1.0,
   "pass": true,
   "mismatched_qids": []
  },
  "gctx_h3_c1rrfce_r1": {
   "run": "d0010_e3_h3_c1rrfce_r1",
   "rule": "ra",
   "split": "holdout3",
   "n_compared": 2684,
   "n_missing_offline": 0,
   "order_match": 1.0,
   "set_match": 1.0,
   "pass": true,
   "mismatched_qids": []
  },
  "gctx_h3_cstar_r1": {
   "run": "d0010_e3_h3_cstar_r1",
   "rule": "rb",
   "split": "holdout3",
   "n_compared": 2684,
   "n_missing_offline": 0,
   "order_match": 1.0,
   "set_match": 1.0,
   "pass": true,
   "mismatched_qids": []
  },
  "gctx_h3_cstar_r2": {
   "run": "d0010_e3_h3_cstar_r2",
   "rule": "rb",
   "split": "holdout3",
   "n_compared": 2684,
   "n_missing_offline": 0,
   "order_match": 1.0,
   "set_match": 1.0,
   "pass": true,
   "mismatched_qids": []
  },
  "gctx_h3_cstar_r3": {
   "run": "d0010_e3_h3_cstar_r3",
   "rule": "rb",
   "split": "holdout3",
   "n_compared": 2684,
   "n_missing_offline": 0,
   "order_match": 1.0,
   "set_match": 1.0,
   "pass": true,
   "mismatched_qids": []
  },
  "gjt_p_bm25": {
   "candidates": {
    "n": 8052,
    "agreement": 0.9853452558370591,
    "pass": true,
    "disagreements": {
     "True->False": 56,
     "False->True": 58,
     "None->False": 3,
     "False->None": 1
    }
   },
   "final_answers": {
    "n": 2684,
    "agreement": 0.9817436661698957,
    "pass": true,
    "disagreements": {
     "False->True": 26,
     "True->False": 23
    }
   }
  },
  "gjt_p_rrf": {
   "candidates": {
    "n": 8052,
    "agreement": 0.9939145553899652,
    "pass": true,
    "disagreements": {
     "True->False": 24,
     "False->True": 25
    }
   },
   "final_answers": {
    "n": 2684,
    "agreement": 0.9977645305514158,
    "pass": true,
    "disagreements": {
     "True->False": 5,
     "False->True": 1
    }
   }
  },
  "gplace_dev_ra": {
   "n_shared": 150,
   "answer_text_match": 0.8266666666666667,
   "n_judged_both": 150,
   "correct_match": 0.9666666666666667
  }
 }
}
```

## dev の 4 規則

```
{
 "n_dev": 2948,
 "rules": {
  "ra": {
   "accuracy": 0.8018995929443691,
   "n_correct": 2364,
   "n_dev": 2948,
   "rows": 2948,
   "failed": 0,
   "unparsed": 1,
   "unjudged": 0,
   "missing": 0
  },
  "rc": {
   "accuracy": 0.7727272727272727,
   "n_correct": 2278,
   "n_dev": 2948,
   "rows": 2948,
   "failed": 0,
   "unparsed": 1,
   "unjudged": 0,
   "missing": 0
  },
  "rb": {
   "accuracy": 0.8039348710990502,
   "n_correct": 2370,
   "n_dev": 2948,
   "rows": 2948,
   "failed": 0,
   "unparsed": 2,
   "unjudged": 0,
   "missing": 0
  },
  "rd": {
   "accuracy": 0.7394843962008141,
   "n_correct": 2180,
   "n_dev": 2948,
   "rows": 2948,
   "failed": 0,
   "unparsed": 1,
   "unjudged": 0,
   "missing": 0
  }
 },
 "chosen": "rb",
 "tie_order": [
  "ra",
  "rc",
  "rb",
  "rd"
 ],
 "versus_ra": {
  "rc": {
   "delta": -0.029172320217096336,
   "ci95": [
    -0.044436906377204884,
    -0.013568521031207599
   ],
   "b_only_rule": 222,
   "c_only_ra": 308,
   "mcnemar_p": 0.0002159683562207335
  },
  "rb": {
   "delta": 0.0020352781546811396,
   "ci95": [
    -0.011533242876526458,
    0.015603799185888738
   ],
   "b_only_rule": 209,
   "c_only_ra": 203,
   "mcnemar_p": 0.8054613538765636
  },
  "rd": {
   "delta": -0.06241519674355495,
   "ci95": [
    -0.07666214382632293,
    -0.048507462686567165
   ],
   "b_only_rule": 143,
   "c_only_ra": 327,
   "mcnemar_p": 1.204140687914987e-17
  }
 },
 "bootstrap": {
  "samples": 10000,
  "seed": 12,
  "unit": "question"
 }
}
```
