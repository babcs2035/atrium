# Iteration 71（p2p.answer_selector_listwise_feature）：回答の選択器に一覧の検証の選好を足す

- 判定：棄却（dev）

## 全ての数値

```
{
 "verdict": {
  "hypothesis": "H-L3（V2L − V2 の H3 のオフライン）",
  "decision": "rejected_dev",
  "label": "棄却（dev）",
  "g_sm_passed": true,
  "g0_passed": true,
  "g_d": {
   "F_star": "V2L",
   "dev_accuracy_V2L_oof": 0.7489823609226595,
   "dev_accuracy_V2c_oof": 0.7479647218453188,
   "n_correct_V2L_oof": 2208,
   "n_correct_V2c_oof": 2205,
   "diff": 0.0010176390773405698,
   "bootstrap_ci95": [
    -0.0010176390773405698,
    0.0030529172320217096
   ],
   "bootstrap": {
    "samples": 10000,
    "seed": 71
   },
   "min_diff": 0.004,
   "min_correct_V2L_oof": 2217,
   "gain": 6,
   "loss": 3,
   "n_chosen_changed": 69,
   "segment_c_V2L_oof": 185,
   "segment_c_V2c_oof": 196,
   "segments_V2L_oof": {
    "a_owner_out": {
     "n": 218,
     "correct": 60,
     "accuracy": 0.27522935779816515,
     "share": 0.07394843962008141
    },
    "b_owner_chosen": {
     "n": 2545,
     "correct": 2041,
     "accuracy": 0.8019646365422397,
     "share": 0.8632971506105834
    },
    "c_owner_in_not_chosen": {
     "n": 185,
     "correct": 107,
     "accuracy": 0.5783783783783784,
     "share": 0.06275440976933515
    }
   },
   "segments_V2c_oof": {
    "a_owner_out": {
     "n": 218,
     "correct": 59,
     "accuracy": 0.2706422018348624,
     "share": 0.07394843962008141
    },
    "b_owner_chosen": {
     "n": 2534,
     "correct": 2031,
     "accuracy": 0.8014996053670087,
     "share": 0.8595658073270014
    },
    "c_owner_in_not_chosen": {
     "n": 196,
     "correct": 115,
     "accuracy": 0.5867346938775511,
     "share": 0.06648575305291723
    }
   },
   "n": 2948,
   "cross_validation": "GroupKFold(5) by the gold inbox",
   "passed": false
  },
  "h3": null,
  "note": "採用でも config.yaml・実機の経路・answer_verifier_selector.json は変えない（主構成の選択器を替えるかは人間の判断）．実機の選択との一致を確かめた範囲は p0007_f6_agree の 300 問だけ（V2 と同じ扱い．運用ルール 11）"
 },
 "smoke": {
  "n_questions": 100,
  "n_calls": 300,
  "errors": {},
  "no_letter_rate": 0.0,
  "overflow_rate": 0.0,
  "n_http_failures_after_retry": 0,
  "n_scored": 300,
  "total_duration_s": {
   "median": 12.895362693500001,
   "p90": 14.573790910100005,
   "mean": 12.831459885916667
  },
  "prompt_eval_count": {
   "median": 7599.5,
   "p90": 8493.700000000003,
   "p99": 11200.449999999995,
   "max": 11641
  },
  "thresholds": {
   "max_no_letter_rate": 0.02,
   "max_overflow_rate": 0.01,
   "http_failures": 0
  },
  "note": "試運転．lw と正誤の関係は見ない（判定に使わない）",
  "passed_i": true,
  "passed_ii": true,
  "passed_iii": true,
  "passed": true
 },
 "g0": {
  "dev_n": 2948,
  "dev_v2c_oof_correct": 2205,
  "dev_expected": [
   2205,
   2948
  ],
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
  "lw_column_check": {
   "v2c_oof_same_with_lw_column": true,
   "v2_fixed_same_with_lw_column": true
  },
  "passed": true
 },
 "describe": {
  "n_questions": 2948,
  "n_calls": 8844,
  "errors": {},
  "n_questions_lw_missing": 0,
  "n_questions_lw_partial_candidates": 0,
  "position_chosen_share_before_rotation": {
   "0": {
    "n": 2948,
    "A": 0.36024423337856176,
    "B": 0.3266621438263229,
    "C": 0.3130936227951153
   },
   "1": {
    "n": 2948,
    "A": 0.35006784260515605,
    "B": 0.33242876526458615,
    "C": 0.3175033921302578
   },
   "2": {
    "n": 2948,
    "A": 0.35651289009497966,
    "B": 0.3368385345997286,
    "C": 0.3066485753052917
   },
   "all": {
    "n": 8844,
    "A": 0.3556083220262325,
    "B": 0.33197648123021256,
    "C": 0.31241519674355495
   }
  },
  "uniform_share": 0.3333333333333333,
  "n_questions_with_all_rotations_scored": 2948,
  "rotation_argmax_agreement_rate": 0.8117367706919946,
  "lw_argmax_standalone_accuracy": {
   "n": 2948,
   "correct": 2149,
   "accuracy": 0.7289687924016283
  },
  "v2c_reference_accuracy": 0.7479647218453188,
  "auroc_lw": {
   "all": {
    "n": 8844,
    "positive_rate": 0.30630936227951155,
    "auroc": 0.9112599102932872
   },
   "owner": {
    "n": 2730,
    "positive_rate": 0.7901098901098901,
    "auroc": 0.6193197034534261
   },
   "non_owner": {
    "n": 6114,
    "positive_rate": 0.09028459273797841,
    "auroc": 0.8250665098051477
   }
  },
  "auroc_v": {
   "all": {
    "n": 8844,
    "positive_rate": 0.30630936227951155,
    "auroc": 0.7699420236748946
   },
   "owner": {
    "n": 2730,
    "positive_rate": 0.7901098901098901,
    "auroc": 0.7686973941734407
   },
   "non_owner": {
    "n": 6114,
    "positive_rate": 0.09028459273797841,
    "auroc": 0.6713565524860727
   }
  },
  "feature_stats_lw": {
   "n_candidates": 8844,
   "mean": -4.39506798949031,
   "std": 4.164628301122188,
   "auc_vs_correct": 0.9112599102932872
  },
  "correlation_lw_v_raw": 0.1800277695716932,
  "correlation_lw_v_within_question_standardised": 0.38870181058526104,
  "n_candidates_with_both": 8844,
  "coef_full_dev": {
   "features": [
    "ce_max",
    "ce_top1",
    "probe_fused",
    "top_score",
    "bm25_max",
    "rrf_max",
    "avg_logprob",
    "log_chars",
    "agree",
    "not_written",
    "v",
    "lw"
   ],
   "V2L": [
    0.3328564775741744,
    0.0967589063205038,
    0.30628415880183363,
    0.0305489612574475,
    0.1415837292586982,
    0.08139582562372,
    0.25754490100662286,
    0.028089707994188858,
    -0.033715945008006884,
    -3.323093692421314,
    0.5668841894217456,
    0.34283290553085727
   ],
   "V2c_full_dev": [
    0.43852902795667614,
    0.1430995437499002,
    0.37269896793792767,
    0.060779257606105676,
    0.15102984686773951,
    0.1008797562762842,
    0.29131535183979507,
    0.03357064829777314,
    -0.04511791080377842,
    -3.388004130549332,
    0.6133613483263197
   ],
   "V2L_intercept": -0.6487053426189835,
   "V2c_intercept": -0.6331920672329037
  },
  "note": "判定に使わない記述（G-L）"
 },
 "g_d": {
  "F_star": "V2L",
  "dev_accuracy_V2L_oof": 0.7489823609226595,
  "dev_accuracy_V2c_oof": 0.7479647218453188,
  "n_correct_V2L_oof": 2208,
  "n_correct_V2c_oof": 2205,
  "diff": 0.0010176390773405698,
  "bootstrap_ci95": [
   -0.0010176390773405698,
   0.0030529172320217096
  ],
  "bootstrap": {
   "samples": 10000,
   "seed": 71
  },
  "min_diff": 0.004,
  "min_correct_V2L_oof": 2217,
  "gain": 6,
  "loss": 3,
  "n_chosen_changed": 69,
  "segment_c_V2L_oof": 185,
  "segment_c_V2c_oof": 196,
  "segments_V2L_oof": {
   "a_owner_out": {
    "n": 218,
    "correct": 60,
    "accuracy": 0.27522935779816515,
    "share": 0.07394843962008141
   },
   "b_owner_chosen": {
    "n": 2545,
    "correct": 2041,
    "accuracy": 0.8019646365422397,
    "share": 0.8632971506105834
   },
   "c_owner_in_not_chosen": {
    "n": 185,
    "correct": 107,
    "accuracy": 0.5783783783783784,
    "share": 0.06275440976933515
   }
  },
  "segments_V2c_oof": {
   "a_owner_out": {
    "n": 218,
    "correct": 59,
    "accuracy": 0.2706422018348624,
    "share": 0.07394843962008141
   },
   "b_owner_chosen": {
    "n": 2534,
    "correct": 2031,
    "accuracy": 0.8014996053670087,
    "share": 0.8595658073270014
   },
   "c_owner_in_not_chosen": {
    "n": 196,
    "correct": 115,
    "accuracy": 0.5867346938775511,
    "share": 0.06648575305291723
   }
  },
  "n": 2948,
  "cross_validation": "GroupKFold(5) by the gold inbox",
  "passed": false
 }
}
```
