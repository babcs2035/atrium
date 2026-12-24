# d0010 B4（Iteration 65）：判定モデルを替えた再採点（記述）

- 判定モデル J_M：phi4-judge:14b-q4k
- 問の数：2683
- G0：{"n_questions": 2683, "delta_Q": -0.012548142626413128, "ci_Q": [-0.028078022114548396, 0.0028574978258168707], "pass": true}
- G-J1：{"smoke": {"model": "phi4-judge:14b-q4k", "n": 50, "unparsed": 0, "unparsed_rate": 0.0, "mean_output_chars": 1030.92, "seconds_total": 107.72644398699049, "seconds_per_item": 2.15452887973981, "urls": 10}, "smoke_pass_unparsed": true, "full_unparsed_rate": 0.005868289502282112, "full_pass_unparsed": true, "gpu_residency_check": "see gpu_ps.log (ollama ps; size_vram == size)"}

## 一致（問 × 実行の単位）
```
{
 "all": {
  "n": 16098,
  "agree": 0.9081252329481924,
  "kappa": 0.6989207784016377,
  "both_correct": 12336,
  "old_correct_new_wrong": 603,
  "old_wrong_new_correct": 876,
  "both_wrong": 2283,
  "kappa_ci95": [
   0.669633918472252,
   0.7272279828947973
  ]
 },
 "P": {
  "n": 8049,
  "agree": 0.9089327866815754,
  "kappa": 0.7100275030495462,
  "both_correct": 6113,
  "old_correct_new_wrong": 306,
  "old_wrong_new_correct": 427,
  "both_wrong": 1203,
  "kappa_ci95": [
   0.6752739399527719,
   0.7432382872895996
  ]
 },
 "C": {
  "n": 8049,
  "agree": 0.9073176792148093,
  "kappa": 0.6869290005468331,
  "both_correct": 6223,
  "old_correct_new_wrong": 297,
  "old_wrong_new_correct": 449,
  "both_wrong": 1080,
  "kappa_ci95": [
   0.6499843639808484,
   0.7220893442826651
  ]
 },
 "unique_items": {
  "n": 4600,
  "agree": 0.905,
  "kappa": 0.7133543614284656,
  "both_correct": 3418,
  "old_correct_new_wrong": 167,
  "old_wrong_new_correct": 270,
  "both_wrong": 745
 },
 "unparsed": {
  "n_items": 4601,
  "none": 27,
  "none_rate": 0.005868289502282112,
  "none_with_empty_output": 0,
  "existing_verdict_conflicts_across_runs": 2
 }
}
```

## Δ と DiD
- Δ_Q = -0.0125，2 段の区間 [-0.0281, 0.0029]，判定 not_non_inferior
- Δ_M = -0.0164，2 段の区間 [-0.0317, -0.0014]，分散の分解 [-0.0314, -0.0014]，判定 not_non_inferior，優越 False
- 3 回の多数決の McNemar（J_M）：{"b_only_p": 191, "c_only_central": 235, "p": 0.03709451584673726, "acc_p": 0.8125232948192322, "acc_c": 0.8289228475587029}
- DiD = -0.0039，区間 [-0.0171, 0.0092]
- 読み方の規則（成功条件 5）：{"did_ci_inside_band": true, "did_ci_excludes_zero": false, "class": "within_delta_band", "same_non_inferiority_verdict_as_J_Q": true}
- 水準：{"old_acc_by_run": {"P": [0.7968691762951919, 0.7976146105106224, 0.7979873276183377], "C": [0.8102869921729408, 0.8099142750652255, 0.8099142750652255]}, "new_acc_by_run": {"P": [0.8132687290346627, 0.8117778606038017, 0.8125232948192322], "C": [0.8289228475587029, 0.8289228475587029, 0.8289228475587029]}, "mean_old": 0.8037644427879239, "mean_new": 0.8207230711889676, "mean_gap_new_minus_old": 0.016958628401043674}
- 不一致の向き：{"P": {"old_wrong_new_correct": 0.053050068331469746, "old_correct_new_wrong": 0.0380171449869549}, "C": {"old_wrong_new_correct": 0.05578332712138154, "old_correct_new_wrong": 0.03689899366380917}, "P_minus_C_up": {"diff": -0.0027332587899117898, "ci95": [-0.012796620698223383, 0.0073301031183998005]}, "P_minus_C_down": {"diff": 0.0011181513231457321, "ci95": [-0.006708907938874394, 0.008945210585165857]}}

## 事前登録の予測の真偽（記述）
{"H-J1": true, "H-J2": false, "H-J3": true, "H-J4": true}

## agent の確かめ（H-J5）
{"strata": {"P|old_wrong_new_correct": {"n": 25, "agent_agrees_with_J_M": 0.92, "agent_correct_rate": 0.92}, "P|old_correct_new_wrong": {"n": 25, "agent_agrees_with_J_M": 0.12, "agent_correct_rate": 0.88}, "C|old_wrong_new_correct": {"n": 25, "agent_agrees_with_J_M": 0.88, "agent_correct_rate": 0.88}, "C|old_correct_new_wrong": {"n": 25, "agent_agrees_with_J_M": 0.08, "agent_correct_rate": 0.92}}, "note": "agent は人手ではない．層化の標本"}
