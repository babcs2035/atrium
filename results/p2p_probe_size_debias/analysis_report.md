# Iteration 68（p2p.probe_size_debias）：H3 の実機の P_sd の判定

- 判定：採用（採用＝(i) hit@3 の下端 > 0 かつ (ii) V2 の差の下端 > −0.01．棄却＝(i) の上端 ≤ 0 または (ii) の上端 < 0（2 段のブートストラップ．種 68））
- (i) 実機の hit@3 P_sd − P-rrf：0.0060 [0.0015, 0.0104]（P_sd 0.9467・P-rrf 0.9408）
- (ii) V2 の正答率 P_sd − P-rrf：0.0011 [-0.0029, 0.0052]（P_sd 0.7986・P-rrf 0.7975）
- Δ_sd ＝ P_sd V2 − C*：-0.0114 [-0.0268, 0.004]．{"non_inferior": false, "superior": false, "inferior": false, "margin": 0.02}

## 全ての数値

```
{
 "decision": "adopted",
 "label": "採用",
 "rule": "採用＝(i) hit@3 の下端 > 0 かつ (ii) V2 の差の下端 > −0.01．棄却＝(i) の上端 ≤ 0 または (ii) の上端 < 0（2 段のブートストラップ．種 68）",
 "main_i_live_hit3_P_sd_minus_P_rrf": {
  "n_questions": 2684,
  "a": 0.9467213114754098,
  "b": 0.9407600596125186,
  "diff": 0.005961251862891204,
  "bootstrap_two_stage_ci95": [
   0.0014903129657228018,
   0.010432190760059613
  ],
  "inbox_clustered_two_stage_ci95": [
   0.0014770776215886237,
   0.010748802378504185
  ],
  "by_run_a": [
   0.9467213114754098,
   0.9467213114754098,
   0.9467213114754098
  ],
  "by_run_b": [
   0.9407600596125186,
   0.9407600596125186,
   0.9407600596125186
  ],
  "gain_majority": 27,
  "loss_majority": 11,
  "error_rows": {
   "p2p_sd_h3_p_r1": 0,
   "p2p_sd_h3_p_r2": 0,
   "p2p_sd_h3_p_r3": 0,
   "d0009_b3icl_h3_rrf": 0,
   "d0010_e3_h3_p_rrf_r2": 0,
   "d0010_e3_h3_p_rrf_r3": 0
  }
 },
 "main_ii_V2_P_sd_minus_P_rrf": {
  "a": 0.7986085227978631,
  "b": 0.7974903714747174,
  "diff": 0.001118151323145744,
  "bootstrap_two_stage_ci95": [
   -0.0028574978258168716,
   0.005218039508013418
  ],
  "inbox_clustered_two_stage_ci95": [
   -0.0033621296350146153,
   0.005406137928956086
  ],
  "by_run_a": [
   0.7987327618337682,
   0.7983600447260529,
   0.7987327618337682
  ],
  "by_run_b": [
   0.7968691762951919,
   0.7976146105106224,
   0.7979873276183377
  ],
  "majority_mcnemar_sd_vs_rrf": {
   "b_only_p": 16,
   "c_only_central": 14,
   "p": 0.855535551905632,
   "acc_p": 0.7987327618337682,
   "acc_c": 0.7979873276183377
  }
 },
 "research_delta_sd_P_sd_V2_minus_C_star": {
  "a": 0.7986085227978631,
  "b": 0.8100385141011306,
  "diff": -0.011429991303267495,
  "bootstrap_two_stage_ci95": [
   -0.026835631755497576,
   0.003975649148962605
  ],
  "inbox_clustered_two_stage_ci95": [
   -0.026626609829095593,
   0.003956515435955892
  ],
  "by_run_a": [
   0.7987327618337682,
   0.7983600447260529,
   0.7987327618337682
  ],
  "by_run_b": [
   0.8102869921729408,
   0.8099142750652255,
   0.8099142750652255
  ],
  "decision_rule_E3_two_stage_only": {
   "non_inferior": false,
   "superior": false,
   "inferior": false,
   "margin": 0.02
  },
  "majority_mcnemar": {
   "b_only_p": 202,
   "c_only_central": 232,
   "p": 0.16383312202779152,
   "acc_p": 0.7987327618337682,
   "acc_c": 0.8099142750652255
  },
  "analytic_ci95_descriptive": [
   -11782077.99395526,
   11782077.971095277
  ]
 },
 "delta_q_P_rrf_V2_minus_C_star_same_questions": {
  "a": 0.7974903714747174,
  "b": 0.8100385141011306,
  "diff": -0.012548142626413239,
  "bootstrap_two_stage_ci95": [
   -0.028078022114548396,
   0.0028574978258168703
  ],
  "inbox_clustered_two_stage_ci95": [
   -0.026891853670572244,
   0.001996422249839936
  ],
  "by_run_a": [
   0.7968691762951919,
   0.7976146105106224,
   0.7979873276183377
  ],
  "by_run_b": [
   0.8102869921729408,
   0.8099142750652255,
   0.8099142750652255
  ]
 },
 "did_delta_sd_minus_delta_q": {
  "note": "C* が共通なので Δ_sd − Δ_Q は P_sd V2 − P-rrf V2 と同じ量（同じ再標本の区間も同じ）",
  "diff": 0.001118151323145744,
  "bootstrap_two_stage_ci95": [
   -0.0028574978258168716,
   0.005218039508013418
  ]
 },
 "n_questions_accuracy": 2683,
 "matrices_info": {
  "n_questions": 2683,
  "runs": {
   "SD": [
    {
     "run": "p2p_sd_h3_p_r1_V2",
     "rows": 2684,
     "failed": 0,
     "unparsed": 1,
     "unjudged": 0
    },
    {
     "run": "p2p_sd_h3_p_r2_V2",
     "rows": 2684,
     "failed": 0,
     "unparsed": 1,
     "unjudged": 0
    },
    {
     "run": "p2p_sd_h3_p_r3_V2",
     "rows": 2684,
     "failed": 0,
     "unparsed": 1,
     "unjudged": 0
    }
   ],
   "RRF": [
    {
     "run": "e3rj_p_rrf_r1_V2",
     "rows": 2684,
     "failed": 0,
     "unparsed": 1,
     "unjudged": 0
    },
    {
     "run": "d0010_e3_h3_p_rrf_r2_V2",
     "rows": 2684,
     "failed": 0,
     "unparsed": 1,
     "unjudged": 0
    },
    {
     "run": "d0010_e3_h3_p_rrf_r3_V2",
     "rows": 2684,
     "failed": 0,
     "unparsed": 1,
     "unjudged": 0
    }
   ],
   "C": [
    {
     "run": "d0010_e3_h3_cstar_r1",
     "rows": 2684,
     "failed": 0,
     "unparsed": 1,
     "unjudged": 0
    },
    {
     "run": "d0010_e3_h3_cstar_r2",
     "rows": 2684,
     "failed": 0,
     "unparsed": 1,
     "unjudged": 0
    },
    {
     "run": "d0010_e3_h3_cstar_r3",
     "rows": 2684,
     "failed": 0,
     "unparsed": 1,
     "unjudged": 0
    }
   ]
  }
 },
 "decomposition_P_sd_V2": {
  "mean_total_difference": -0.011429991303267495,
  "mean_contribution": {
   "a_owner_out": -0.011181513231457328,
   "b_owner_chosen": 0.009069449621070985,
   "c_owner_in_not_chosen": -0.009317927692881103
  },
  "mean_n": {
   "a_owner_out": 143.0,
   "b_owner_chosen": 2377.3333333333335,
   "c_owner_in_not_chosen": 162.66666666666666
  },
  "a_by_owner_quartile": {
   "Q1": {
    "n_questions": 444,
    "a_n_mean": 23.0,
    "a_share_within_mean": 0.0518018018018018,
    "a_contribution_to_total_mean": -0.0007454342154304881
   },
   "Q2": {
    "n_questions": 740,
    "a_n_mean": 42.0,
    "a_share_within_mean": 0.05675675675675676,
    "a_contribution_to_total_mean": -0.0026090197540067097
   },
   "Q3": {
    "n_questions": 740,
    "a_n_mean": 40.0,
    "a_share_within_mean": 0.05405405405405406,
    "a_contribution_to_total_mean": -0.0014908684308609758
   },
   "Q4": {
    "n_questions": 759,
    "a_n_mean": 38.0,
    "a_share_within_mean": 0.05006587615283267,
    "a_contribution_to_total_mean": -0.0063361908311591495
   }
  },
  "per_run": [
   {
    "a_owner_out": {
     "n": 143,
     "share": 0.05329854640327991,
     "p2p_accuracy": 0.2937062937062937,
     "central_accuracy": 0.5034965034965035,
     "contribution_to_diff": -0.011181513231457328
    },
    "b_owner_chosen": {
     "n": 2377,
     "share": 0.8859485650391353,
     "p2p_accuracy": 0.843920908708456,
     "central_accuracy": 0.8335436825129715,
     "contribution_to_diff": 0.009193688656976048
    },
    "c_owner_in_not_chosen": {
     "n": 163,
     "share": 0.060752888557584796,
     "p2p_accuracy": 0.5828220858895705,
     "central_accuracy": 0.7361963190184049,
     "contribution_to_diff": -0.009317927692881103
    },
    "total": {
     "n": 2683,
     "p2p_accuracy": 0.7987327618337682,
     "central_accuracy": 0.8100385141011306,
     "difference": -0.011305752267362412
    },
    "sum_of_contributions": -0.011305752267362383,
    "ratio_R": 1.8131868131868125
   },
   {
    "a_owner_out": {
     "n": 143,
     "share": 0.05329854640327991,
     "p2p_accuracy": 0.2937062937062937,
     "central_accuracy": 0.5034965034965035,
     "contribution_to_diff": -0.011181513231457328
    },
    "b_owner_chosen": {
     "n": 2378,
     "share": 0.8863212821468506,
     "p2p_accuracy": 0.8435660218671153,
     "central_accuracy": 0.8336136809643958,
     "contribution_to_diff": 0.008820971549260854
    },
    "c_owner_in_not_chosen": {
     "n": 162,
     "share": 0.06038017144986955,
     "p2p_accuracy": 0.5802469135802469,
     "central_accuracy": 0.7345679012345679,
     "contribution_to_diff": -0.009317927692881103
    },
    "total": {
     "n": 2683,
     "p2p_accuracy": 0.7983600447260529,
     "central_accuracy": 0.8100385141011306,
     "difference": -0.01167846937507766
    },
    "sum_of_contributions": -0.011678469375077577,
    "ratio_R": 1.755319148936169
   },
   {
    "a_owner_out": {
     "n": 143,
     "share": 0.05329854640327991,
     "p2p_accuracy": 0.2937062937062937,
     "central_accuracy": 0.5034965034965035,
     "contribution_to_diff": -0.011181513231457328
    },
    "b_owner_chosen": {
     "n": 2377,
     "share": 0.8859485650391353,
     "p2p_accuracy": 0.843920908708456,
     "central_accuracy": 0.8335436825129715,
     "contribution_to_diff": 0.009193688656976048
    },
    "c_owner_in_not_chosen": {
     "n": 163,
     "share": 0.060752888557584796,
     "p2p_accuracy": 0.5828220858895705,
     "central_accuracy": 0.7361963190184049,
     "contribution_to_diff": -0.009317927692881103
    },
    "total": {
     "n": 2683,
     "p2p_accuracy": 0.7987327618337682,
     "central_accuracy": 0.8100385141011306,
     "difference": -0.011305752267362412
    },
    "sum_of_contributions": -0.011305752267362383,
    "ratio_R": 1.8131868131868125
   }
  ]
 },
 "decomposition_P_rrf_V2": {
  "mean_total_difference": -0.012548142626413239,
  "mean_contribution": {
   "a_owner_out": -0.011926947446887813,
   "b_owner_chosen": 0.008324015405640463,
   "c_owner_in_not_chosen": -0.00894521058516586
  },
  "mean_n": {
   "a_owner_out": 159.0,
   "b_owner_chosen": 2349.6666666666665,
   "c_owner_in_not_chosen": 174.33333333333334
  },
  "a_by_owner_quartile": {
   "Q1": {
    "n_questions": 444,
    "a_n_mean": 33.0,
    "a_share_within_mean": 0.07432432432432433,
    "a_contribution_to_total_mean": -0.001863585538576221
   },
   "Q2": {
    "n_questions": 740,
    "a_n_mean": 53.0,
    "a_share_within_mean": 0.07162162162162163,
    "a_contribution_to_total_mean": -0.003354453969437198
   },
   "Q3": {
    "n_questions": 740,
    "a_n_mean": 41.0,
    "a_share_within_mean": 0.055405405405405415,
    "a_contribution_to_total_mean": -0.0018635855385762204
   },
   "Q4": {
    "n_questions": 759,
    "a_n_mean": 32.0,
    "a_share_within_mean": 0.04216073781291172,
    "a_contribution_to_total_mean": -0.004845322400298174
   }
  },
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
  ]
 },
 "exposure": {
  "P_sd": {
   "total_docs": 73772,
   "runs": {
    "p2p_sd_h3_p_r1": {
     "E_any_requester": 0.3361709049503877,
     "E_any_total": 0.3361709049503877,
     "E_pair_total": 0.5503171935151548,
     "n_gpu_recipients": 10
    },
    "p2p_sd_h3_p_r2": {
     "E_any_requester": 0.3361709049503877,
     "E_any_total": 0.3361709049503877,
     "E_pair_total": 0.5503171935151548,
     "n_gpu_recipients": 10
    },
    "p2p_sd_h3_p_r3": {
     "E_any_requester": 0.3361709049503877,
     "E_any_total": 0.3361709049503877,
     "E_pair_total": 0.5503171935151548,
     "n_gpu_recipients": 10
    }
   }
  },
  "P_rrf": {
   "total_docs": 73772,
   "runs": {
    "d0009_b3icl_h3_rrf": {
     "E_any_requester": 0.35901154909721844,
     "E_any_total": 0.35901154909721844,
     "E_pair_total": 0.6013663720652822,
     "n_gpu_recipients": 10
    },
    "d0010_e3_h3_p_rrf_r2": {
     "E_any_requester": 0.35901154909721844,
     "E_any_total": 0.35901154909721844,
     "E_pair_total": 0.6013663720652822,
     "n_gpu_recipients": 10
    },
    "d0010_e3_h3_p_rrf_r3": {
     "E_any_requester": 0.35901154909721844,
     "E_any_total": 0.35901154909721844,
     "E_pair_total": 0.6013663720652822,
     "n_gpu_recipients": 10
    }
   }
  }
 },
 "probe_cost": {
  "probe_bytes_per_question_P_sd": [
   11358.648658718332,
   11358.634500745156,
   11358.595007451564
  ],
  "probe_bytes_per_question_P_rrf_r2_r3": [
   9248.804023845007,
   9248.97950819672
  ],
  "probe_bytes_increase_per_question": 2109.734289617485,
  "size_values_per_probe_response": 5,
  "size_values_per_question": 120,
  "inboxes_whose_size_the_requester_learns_h3": 150,
  "inboxes_total": 150
 },
 "crag_score": {
  "lambda": 1.0,
  "P_sd_V2": {
   "correct": 0.7986085227978631,
   "dont_know": 0.02087215803205367,
   "fabricated": 0.18051931917008324,
   "fabricated_upper": 0.18051931917008324,
   "fabricated_lexmax": 0.2013914772021369,
   "abstain_unparsed": 0.0,
   "unjudged": 0.0,
   "score": 0.6180892036277799,
   "score_upper": 0.6180892036277799,
   "score_floor": 0.5972170455957262
  },
  "P_rrf_V2": {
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
  "P_sd_minus_P_rrf_V2": {
   "diff": 0.00186358553857624,
   "bootstrap_two_stage_ci95": [
    -0.0060877127593489885,
    0.01006336190831159
   ]
  },
  "P_sd_minus_C_star": {
   "diff": -0.016275313703565608,
   "bootstrap_two_stage_ci95": [
    -0.04609268232078519,
    0.013169337805938625
   ]
  }
 },
 "bootstrap": {
  "samples": 10000,
  "seed": 68
 },
 "note": "採用でも config.yaml の既定と主構成は変えない（主構成へ入れるか，通数を新しく渡すことを許すかは人間の判断）"
}
```
