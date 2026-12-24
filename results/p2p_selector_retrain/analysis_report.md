# Iteration 70（p2p.answer_selector_retrain_current_prompt）：回答の選択器を新しい dev で学び直す

- 判定：棄却（dev）

## 全ての数値

```
{
 "verdict": {
  "hypothesis": "H-RT3（V2c − V2 の H3 のオフライン）",
  "decision": "rejected_dev",
  "label": "棄却（dev）",
  "g_c_passed": true,
  "g0_passed": true,
  "g_d": {
   "F_star": "V2c",
   "dev_accuracy_V2c_oof": 0.7479647218453188,
   "dev_accuracy_V2_fixed": 0.7486431478968792,
   "n_correct_V2c_oof": 2205,
   "n_correct_V2_fixed": 2207,
   "diff": -0.0006784260515603799,
   "bootstrap_ci95": [
    -0.0016960651289009499,
    0.0
   ],
   "bootstrap": {
    "samples": 10000,
    "seed": 70
   },
   "min_diff": 0.004,
   "gain": 0,
   "loss": 2,
   "n_chosen_changed": 13,
   "segment_c_V2c_oof": 196,
   "segment_c_V2_fixed": 196,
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
   "segments_V2_fixed": {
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
     "correct": 117,
     "accuracy": 0.5969387755102041,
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
 "g_c": {
  "run_id": "p2p_rt_dev_p_rrf",
  "differing_config_keys": {
   "experiment.question_split": [
    "holdout3",
    "dev"
   ]
  },
  "keys_only_in_new": {
   "experiment.acl_filter": "none",
   "routing.owner_size_family": "lin",
   "experiment.question_ids_path": null,
   "experiment.acl_roles_path": null,
   "experiment.transport": "plain",
   "routing.owner_size_weight": 0.0,
   "cluster.logical_devices": null,
   "cluster.slot_placement": "slot_lpt"
  },
  "keys_only_in_new_not_at_default": {},
  "keys_only_in_reference": {},
  "n_rows": 2948,
  "n_unique_qids": 2948,
  "same_questions_as_old_dev": true,
  "n_rows_without_candidates_or_with_error": 0,
  "qids_without_answer": [],
  "failures": 0,
  "question_split": "dev",
  "started_at": 1798117509.1768632,
  "finished_at": 1798120789.1487956,
  "passed": true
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
 "dev_shift": {
  "old_dev": {
   "name": "d0009_b3s_dev",
   "n": 2948,
   "hit_at_3": 0.9260515603799185,
   "candidate_ceiling": 0.75,
   "fixed_V2_accuracy": 0.7299864314789688,
   "fixed_V2_gap_to_ceiling": 0.0200135685210312,
   "features": {
    "ce_max": {
     "n_candidates": 8844,
     "mean": 0.5380335105577345,
     "std": 0.4088630062527462,
     "auc_vs_correct": 0.9078663754927181
    },
    "ce_top1": {
     "n_candidates": 8844,
     "mean": 0.44829382293742875,
     "std": 0.42515868439703614,
     "auc_vs_correct": 0.8819114313058091
    },
    "probe_fused": {
     "n_candidates": 8844,
     "mean": 10.049014781503747,
     "std": 5.322674963237432,
     "auc_vs_correct": 0.8888676051960769
    },
    "top_score": {
     "n_candidates": 8844,
     "mean": 0.4536571747213535,
     "std": 0.09417008274679123,
     "auc_vs_correct": 0.7750783560236773
    },
    "bm25_max": {
     "n_candidates": 8844,
     "mean": 28.278996426460075,
     "std": 13.334792037182439,
     "auc_vs_correct": 0.747049921362999
    },
    "rrf_max": {
     "n_candidates": 8844,
     "mean": 0.031558174269640714,
     "std": 0.0022852071041803926,
     "auc_vs_correct": 0.7489323472576737
    },
    "avg_logprob": {
     "n_candidates": 8844,
     "mean": -0.1790565765029112,
     "std": 0.10482982756082936,
     "auc_vs_correct": 0.7834207254248072
    },
    "log_chars": {
     "n_candidates": 8844,
     "mean": 4.7796581518177925,
     "std": 0.826747724778148,
     "auc_vs_correct": 0.41792832610570074
    },
    "agree": {
     "n_candidates": 8844,
     "mean": 0.5378621515626638,
     "std": 0.2728309850660175,
     "auc_vs_correct": 0.45822154304438195
    },
    "not_written": {
     "n_candidates": 8844,
     "mean": 0.40637720488466755,
     "std": 0.49115656590825746,
     "auc_vs_correct": 0.21962506874782092
    },
    "v": {
     "n_candidates": 8844,
     "mean": -0.215983160180981,
     "std": 7.448045536594491,
     "auc_vs_correct": 0.7732525226266151
    }
   }
  },
  "new_dev": {
   "name": "p2p_rt_dev_p_rrf",
   "n": 2948,
   "hit_at_3": 0.9260515603799185,
   "candidate_ceiling": 0.7703527815468114,
   "fixed_V2_accuracy": 0.7486431478968792,
   "fixed_V2_gap_to_ceiling": 0.02170963364993217,
   "features": {
    "ce_max": {
     "n_candidates": 8844,
     "mean": 0.5312112878904564,
     "std": 0.40931165351899407,
     "auc_vs_correct": 0.9121159418197002
    },
    "ce_top1": {
     "n_candidates": 8844,
     "mean": 0.44512746775205436,
     "std": 0.42448749186645574,
     "auc_vs_correct": 0.8855372369502124
    },
    "probe_fused": {
     "n_candidates": 8844,
     "mean": 10.049014781503747,
     "std": 5.322674963237432,
     "auc_vs_correct": 0.8943088374259125
    },
    "top_score": {
     "n_candidates": 8844,
     "mean": 0.4536571747213535,
     "std": 0.09417008274679121,
     "auc_vs_correct": 0.7800247176320412
    },
    "bm25_max": {
     "n_candidates": 8844,
     "mean": 28.27899642646008,
     "std": 13.334792037182439,
     "auc_vs_correct": 0.7500108154682555
    },
    "rrf_max": {
     "n_candidates": 8844,
     "mean": 0.031558174269640714,
     "std": 0.002285207104180392,
     "auc_vs_correct": 0.7481322032297184
    },
    "avg_logprob": {
     "n_candidates": 8844,
     "mean": -0.1783487244142266,
     "std": 0.1044166569521933,
     "auc_vs_correct": 0.7896175114916231
    },
    "log_chars": {
     "n_candidates": 8844,
     "mean": 4.793196786939369,
     "std": 0.8206675227493996,
     "auc_vs_correct": 0.4179643874759585
    },
    "agree": {
     "n_candidates": 8844,
     "mean": 0.5425550530100873,
     "std": 0.27024119830463056,
     "auc_vs_correct": 0.46652469672313873
    },
    "not_written": {
     "n_candidates": 8844,
     "mean": 0.4095431931252827,
     "std": 0.49174949526159156,
     "auc_vs_correct": 0.2138548404710911
    },
    "v": {
     "n_candidates": 8844,
     "mean": -0.17654311124151162,
     "std": 7.39802419858995,
     "auc_vs_correct": 0.7699420236748946
    }
   }
  },
  "new_dev_live_max_score": {
   "n": 2948,
   "correct": 1903,
   "accuracy": 0.6455223880597015
  },
  "coef": {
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
    "v"
   ],
   "V2_fixed": [
    0.4487150250248549,
    0.12806045988335293,
    0.35675185026224326,
    0.06151749272718974,
    0.13128776533405506,
    0.11714170242846406,
    0.3016815083314685,
    0.020626555537919044,
    -0.06627645784823433,
    -3.2985787502513575,
    0.6097354830568366
   ],
   "V2c_full_new_dev": [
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
   "V2_intercept": -0.721509548305892,
   "V2c_intercept": -0.6331920672329037
  },
  "note": "判定に使わない記述（G-S）"
 },
 "g_d": {
  "F_star": "V2c",
  "dev_accuracy_V2c_oof": 0.7479647218453188,
  "dev_accuracy_V2_fixed": 0.7486431478968792,
  "n_correct_V2c_oof": 2205,
  "n_correct_V2_fixed": 2207,
  "diff": -0.0006784260515603799,
  "bootstrap_ci95": [
   -0.0016960651289009499,
   0.0
  ],
  "bootstrap": {
   "samples": 10000,
   "seed": 70
  },
  "min_diff": 0.004,
  "gain": 0,
  "loss": 2,
  "n_chosen_changed": 13,
  "segment_c_V2c_oof": 196,
  "segment_c_V2_fixed": 196,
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
  "segments_V2_fixed": {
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
    "correct": 117,
    "accuracy": 0.5969387755102041,
    "share": 0.06648575305291723
   }
  },
  "n": 2948,
  "cross_validation": "GroupKFold(5) by the gold inbox",
  "passed": false
 }
}
```
