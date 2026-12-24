# Iteration 69（p2p.answer_selector_choice_model）：回答の選択器の形の評価

- 判定：棄却（dev）

## 全ての数値

```
{
 "verdict": {
  "hypothesis": "H-CL3（F* − V2 の H3 のオフライン）",
  "decision": "rejected_dev",
  "label": "棄却（dev）",
  "g_d": {
   "F_star": "CLg",
   "dev_accuracy_F_star": 0.7327001356852103,
   "dev_accuracy_V2": 0.730325644504749,
   "diff": 0.0023744911804613297,
   "bootstrap_ci95": [
    -0.0010176390773405698,
    0.005766621438263229
   ],
   "bootstrap": {
    "samples": 10000,
    "seed": 69
   },
   "min_diff": 0.004,
   "gain": 17,
   "loss": 10,
   "n": 2948,
   "passed": false
  },
  "h3": null,
  "note": "採用でも config.yaml・実機の経路・answer_verifier_selector.json は変えない（主構成の選択器を替えるかは人間の判断）"
 },
 "g0": {
  "dev_n": 2948,
  "dev_v2_oof_correct": 2153,
  "dev_expected": [
   2153,
   2948
  ],
  "v2_oof_equals_cross_validated_choices": true,
  "h3_runs_vs_existing_V2_derived": {
   "e3rj_p_rrf_r1": {
    "n": 2684,
    "n_mismatched": 0,
    "mismatched_qids": []
   },
   "d0010_e3_h3_p_rrf_r2": {
    "n": 2684,
    "n_mismatched": 0,
    "mismatched_qids": []
   },
   "d0010_e3_h3_p_rrf_r3": {
    "n": 2684,
    "n_mismatched": 0,
    "mismatched_qids": []
   }
  },
  "passed": true
 },
 "dev_selection": {
  "n_dev": 2948,
  "forms": {
   "V2": {
    "n_correct": 2153,
    "accuracy": 0.730325644504749,
    "diff_vs_V2": 0.0,
    "n_chosen_changed_vs_V2": 0,
    "gain_vs_V2": 0,
    "loss_vs_V2": 0,
    "segment_c": 196,
    "segments": {
     "a_owner_out": {
      "n": 218,
      "correct": 61,
      "accuracy": 0.2798165137614679,
      "share": 0.07394843962008141
     },
     "b_owner_chosen": {
      "n": 2534,
      "correct": 1982,
      "accuracy": 0.7821625887924231,
      "share": 0.8595658073270014
     },
     "c_owner_in_not_chosen": {
      "n": 196,
      "correct": 110,
      "accuracy": 0.5612244897959183,
      "share": 0.06648575305291723
     }
    }
   },
   "CLg": {
    "n_correct": 2160,
    "accuracy": 0.7327001356852103,
    "diff_vs_V2": 0.002374491180461291,
    "n_chosen_changed_vs_V2": 143,
    "gain_vs_V2": 17,
    "loss_vs_V2": 10,
    "segment_c": 194,
    "segments": {
     "a_owner_out": {
      "n": 218,
      "correct": 61,
      "accuracy": 0.2798165137614679,
      "share": 0.07394843962008141
     },
     "b_owner_chosen": {
      "n": 2536,
      "correct": 1991,
      "accuracy": 0.7850946372239748,
      "share": 0.8602442333785617
     },
     "c_owner_in_not_chosen": {
      "n": 194,
      "correct": 108,
      "accuracy": 0.5567010309278351,
      "share": 0.06580732700135686
     }
    }
   },
   "CLq": {
    "n_correct": 2156,
    "accuracy": 0.7313432835820896,
    "diff_vs_V2": 0.0010176390773405375,
    "n_chosen_changed_vs_V2": 44,
    "gain_vs_V2": 4,
    "loss_vs_V2": 1,
    "segment_c": 193,
    "segments": {
     "a_owner_out": {
      "n": 218,
      "correct": 62,
      "accuracy": 0.28440366972477066,
      "share": 0.07394843962008141
     },
     "b_owner_chosen": {
      "n": 2537,
      "correct": 1984,
      "accuracy": 0.7820260149783208,
      "share": 0.8605834464043419
     },
     "c_owner_in_not_chosen": {
      "n": 193,
      "correct": 110,
      "accuracy": 0.5699481865284974,
      "share": 0.06546811397557666
     }
    }
   },
   "PWg": {
    "n_correct": 2152,
    "accuracy": 0.7299864314789688,
    "diff_vs_V2": -0.00033921302578021617,
    "n_chosen_changed_vs_V2": 172,
    "gain_vs_V2": 16,
    "loss_vs_V2": 17,
    "segment_c": 205,
    "segments": {
     "a_owner_out": {
      "n": 218,
      "correct": 62,
      "accuracy": 0.28440366972477066,
      "share": 0.07394843962008141
     },
     "b_owner_chosen": {
      "n": 2525,
      "correct": 1981,
      "accuracy": 0.7845544554455446,
      "share": 0.8565128900949797
     },
     "c_owner_in_not_chosen": {
      "n": 205,
      "correct": 109,
      "accuracy": 0.5317073170731708,
      "share": 0.06953867028493894
     }
    }
   }
  },
  "folds": [
   {
    "fold": 0,
    "n": 592,
    "accuracy": {
     "V2": 0.7162162162162162,
     "CLg": 0.7111486486486487,
     "CLq": 0.7195945945945946,
     "PWg": 0.7128378378378378
    },
    "best_form": "CLq"
   },
   {
    "fold": 1,
    "n": 589,
    "accuracy": {
     "V2": 0.7436332767402377,
     "CLg": 0.7487266553480475,
     "CLq": 0.7470288624787776,
     "PWg": 0.7487266553480475
    },
    "best_form": "CLg"
   },
   {
    "fold": 2,
    "n": 589,
    "accuracy": {
     "V2": 0.7249575551782682,
     "CLg": 0.7283531409168081,
     "CLq": 0.7249575551782682,
     "PWg": 0.7266553480475382
    },
    "best_form": "CLg"
   },
   {
    "fold": 3,
    "n": 585,
    "accuracy": {
     "V2": 0.7316239316239316,
     "CLg": 0.7350427350427351,
     "CLq": 0.7299145299145299,
     "PWg": 0.7350427350427351
    },
    "best_form": "CLg"
   },
   {
    "fold": 4,
    "n": 593,
    "accuracy": {
     "V2": 0.7352445193929174,
     "CLg": 0.7403035413153457,
     "CLq": 0.7352445193929174,
     "PWg": 0.7268128161888702
    },
    "best_form": "CLg"
   }
  ],
  "selection": {
   "chosen": "CLg",
   "best_dev_accuracy": 0.7327001356852103,
   "within_tolerance": [
    "CLg",
    "CLq"
   ]
  },
  "F_star": "CLg",
  "F_star_full_dev_coef": {
   "ce_max": 1.2984391509527333,
   "ce_top1": -0.09428858071992585,
   "probe_fused": 0.2676733088790846,
   "top_score": 0.04896527840518534,
   "bm25_max": -0.046869142131580416,
   "rrf_max": 0.2748103312415905,
   "avg_logprob": 0.4005367733495937,
   "log_chars": 0.023933690555508685,
   "agree": -0.09353166945359223,
   "not_written": -2.587603758508692,
   "v": 0.663749243199674
  },
  "cross_validation": "GroupKFold(5) by the gold inbox"
 },
 "g_d": {
  "F_star": "CLg",
  "dev_accuracy_F_star": 0.7327001356852103,
  "dev_accuracy_V2": 0.730325644504749,
  "diff": 0.0023744911804613297,
  "bootstrap_ci95": [
   -0.0010176390773405698,
   0.005766621438263229
  ],
  "bootstrap": {
   "samples": 10000,
   "seed": 69
  },
  "min_diff": 0.004,
  "gain": 17,
  "loss": 10,
  "n": 2948,
  "passed": false
 },
 "iia": {
  "run_a": "e3rj_p_rrf_r1",
  "run_b": "p2p_sd_h3_p_r1",
  "n_same_owner_status_other_candidates_differ": 1180,
  "n_with_two_common_candidates": 1086,
  "V2": {
   "n_pairs_two_common": 1086,
   "n_tied_preference": 0,
   "n_strict_preference": 1086,
   "n_swapped": 21,
   "swapped_share_of_pairs": 0.019337016574585635,
   "gain_P_sd_over_P_rrf": 1,
   "loss_P_sd_vs_P_rrf": 1
  },
  "F_star": {
   "n_pairs_two_common": 1086,
   "n_tied_preference": 0,
   "n_strict_preference": 1086,
   "n_swapped": 4,
   "swapped_share_of_pairs": 0.003683241252302026,
   "gain_P_sd_over_P_rrf": 1,
   "loss_P_sd_vs_P_rrf": 0
  }
 }
}
```
