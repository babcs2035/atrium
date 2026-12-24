# d0010 B3（Iteration 64）数値の一覧（評価は含まない）

## 較正（ECE_15 等幅．帰無は y ~ Bernoulli(c) の 1,000 回）

| 確信度/集合/較正 | n | 正答率 | 平均の確信度 | ECE_15 [95% 区間] | 帰無の平均 | 帰無の 95% 点 | ECE−帰無の区間 | 読み | Brier | AUROC |
|---|---|---|---|---|---|---|---|---|---|---|
| c_V2/dev/none | 2948 | 0.7303 | 0.7329 | 0.0192 [0.0177, 0.0390] | 0.0190 | 0.0268 | [-0.0017, 0.0201] | no_detectable_deviation | 0.1676 | 0.7245 |
| c_V2/dev/platt | 2948 | 0.7303 | 0.7303 | 0.0210 [0.0183, 0.0402] | 0.0190 | 0.0268 | [-0.0008, 0.0214] | no_detectable_deviation | 0.1676 | 0.7245 |
| c_V2/dev/isotonic | 2948 | 0.7303 | 0.7303 | 0.0000 [0.0098, 0.0273] | 0.0177 | 0.0265 | [-0.0082, 0.0096] | no_detectable_deviation | 0.1653 | 0.7313 |
| c_V2/h4/none | 2586 | 0.7761 | 0.7308 | 0.0475 [0.0385, 0.0642] | 0.0204 | 0.0286 | [0.0179, 0.0442] | small_deviation | 0.1411 | 0.7639 |
| c_V2/h4/platt | 2586 | 0.7761 | 0.7283 | 0.0495 [0.0407, 0.0663] | 0.0204 | 0.0284 | [0.0199, 0.0463] | small_deviation | 0.1413 | 0.7639 |
| c_V2/h4/isotonic | 2586 | 0.7761 | 0.7281 | 0.0507 [0.0396, 0.0666] | 0.0195 | 0.0276 | [0.0203, 0.0475] | deviation_underconfident | 0.1416 | 0.7626 |
| c_A/dev/none | 2948 | 0.7303 | 0.8635 | 0.1922 [0.1795, 0.2083] | 0.0087 | 0.0117 | [0.1708, 0.1997] | deviation_overconfident | 0.2035 | 0.7055 |
| c_A/dev/platt | 2948 | 0.7303 | 0.7303 | 0.0272 [0.0211, 0.0450] | 0.0181 | 0.0266 | [0.0031, 0.0269] | small_deviation | 0.1627 | 0.7055 |
| c_A/dev/isotonic | 2948 | 0.7303 | 0.7303 | 0.0000 [0.0086, 0.0259] | 0.0163 | 0.0251 | [-0.0074, 0.0098] | no_detectable_deviation | 0.1601 | 0.7142 |
| c_A/h4/none | 2586 | 0.7761 | 0.8517 | 0.1472 [0.1341, 0.1633] | 0.0097 | 0.0130 | [0.1251, 0.1530] | deviation_overconfident | 0.1610 | 0.7645 |
| c_A/h4/platt | 2586 | 0.7761 | 0.7238 | 0.0551 [0.0445, 0.0708] | 0.0195 | 0.0282 | [0.0250, 0.0513] | deviation_underconfident | 0.1353 | 0.7645 |
| c_A/h4/isotonic | 2586 | 0.7761 | 0.7231 | 0.0553 [0.0448, 0.0712] | 0.0174 | 0.0258 | [0.0268, 0.0536] | deviation_underconfident | 0.1362 | 0.7583 |

9 実行の c_V2 の ECE_15：平均 0.0554・標準偏差 0.0003・範囲 [0.0548, 0.0557]

## 部分点（H4 の V2 の最終回答．qwen3:8b の 4 分類）

- n = 2586・分布 = {'perfect': 1774, 'incorrect': 345, 'acceptable': 453, 'missing': 13, 'None': 1}・未判定 = 0.0004
- truthfulness_h = 0.6404・3 値の CRAG 式（同じ問）= 0.5714・差 = 0.0691 [0.04951644100580271, 0.08936170212765958]
- 2 値にまとめた既存の正誤との一致 = 0.9106
- agent の確かめ = {'n': 100, 'agreement': 0.61, 'kappa_4class': 0.460431654676259, 'binary_agreement': 0.89, 'per_judge_class': {'perfect': {'n_judge': 29, 'agree': 1.0}, 'acceptable': {'n_judge': 29, 'agree': 0.10344827586206896}, 'missing': {'n_judge': 13, 'agree': 0.46153846153846156}, 'incorrect': {'n_judge': 29, 'agree': 0.7931034482758621}}, 'confusion': {'acceptable->acceptable': 3, 'acceptable->incorrect': 1, 'acceptable->perfect': 25, 'incorrect->acceptable': 3, 'incorrect->incorrect': 23, 'incorrect->missing': 2, 'incorrect->perfect': 1, 'missing->acceptable': 4, 'missing->incorrect': 1, 'missing->missing': 6, 'missing->perfect': 2, 'perfect->perfect': 29}, 'agent_distribution': {'missing': 8, 'incorrect': 25, 'perfect': 57, 'acceptable': 10}}
- 「出せる」の規則 = {'unjudged_rate_le_0.02': True, 'binary_agreement_ge_0.90': True, 'acceptable_agent_agreement_ge_0.70': False, 'n_acceptable_checked': 29}・結果 = False
