# NSGA-III 四目标 30-seed 扩展分析

完成配对数：90/90；每系统 30 seeds（0–29）。结果仅用于探索性验证，未进行显著性检验。

Δ = NSGA-III − NSGA-II；std 为样本标准差（ddof=1）。k 无预设优劣方向。历史 runtime 不构成受控性能比较。

|系统|指标|n|NSGA-II mean|NSGA-III mean|Δ mean|Better/Worse/Tie|
|---|---|---:|---:|---:|---:|---|
|jpetstore|coupling|30|0.261646|0.272593|+0.0109465|3/20/7|
|jpetstore|cohesion|30|5.0119|4.89278|-0.119127|9/17/4|
|jpetstore|imbalance|30|0.123978|0.0117851|-0.112193|24/1/5|
|jpetstore|f_semantic|30|0.515868|0.525903|+0.0100343|14/16/0|
|jpetstore|semantic_retention|30|0.484132|0.474097|-0.0100343|14/16/0|
|jpetstore|modularity|30|0.435131|0.430415|-0.00471666|6/24/0|
|jpetstore|k|30|4|4|+0|无方向 / tie=30|
|jpetstore|runtime_seconds|30|8.07327|8.6865|+0.613225|5/25/0|
|daytrader|coupling|30|0.458564|0.469004|+0.0104397|13/17/0|
|daytrader|cohesion|30|6.86762|12.7651|+5.89748|19/11/0|
|daytrader|imbalance|30|0.658889|0.596715|-0.0621737|17/13/0|
|daytrader|f_semantic|30|0.61984|0.611286|-0.00855377|12/18/0|
|daytrader|semantic_retention|30|0.38016|0.388714|+0.00855377|12/18/0|
|daytrader|modularity|30|0.274245|0.200462|-0.0737834|5/25/0|
|daytrader|k|30|9.06667|7.06667|-2|无方向 / tie=5|
|daytrader|runtime_seconds|30|10.4907|9.73247|-0.758251|27/3/0|
|xerces|coupling|30|0.235397|0.234962|-0.000435179|16/14/0|
|xerces|cohesion|30|3.78036|4.09467|+0.314313|17/13/0|
|xerces|imbalance|30|1.20558|1.18233|-0.0232483|20/10/0|
|xerces|f_semantic|30|0.414628|0.417719|+0.00309102|12/18/0|
|xerces|semantic_retention|30|0.585372|0.582281|-0.00309102|12/18/0|
|xerces|modularity|30|0.637306|0.637541|+0.00023544|15/15/0|
|xerces|k|30|28.4667|27.9333|-0.533333|无方向 / tie=8|
|xerces|runtime_seconds|30|75.1784|76.6137|+1.43532|20/10/0|

完整 mean/median/std、逐 seed 差值见 selected_summary.csv、paired_deltas.csv。Pareto objective ranges、HV 和相关性见 pareto_per_seed.csv 与 pareto_summary.csv。

4D HV 使用原理论 3D bounds 加 semantic [0,1]，统一 reference point=(1.1,1.1,1.1,1.1)；复用现有 HV 实现，不使用每次 front 的经验范围归一化。

## 各系统观察

### jpetstore
完成 30 对，selected partition 相同 0 对。semantic loss 均值变化 +0.0100343，改善/退化/持平=14/16/0。
改善语义的 14 个 seeds 中，11 个至少有一个结构目标退化；平均 front partition Jaccard=0.046。
selected 均值 Δ：coupling=+0.0109465, cohesion=-0.119127, imbalance=-0.112193, modularity=-0.00471666, k=+0。
平均非支配解数 II/III=99.97/100.00；4D HV=0.282432/0.282256；semantic–coupling Spearman 均值=0.348/0.024。

### daytrader
完成 30 对，selected partition 相同 0 对。semantic loss 均值变化 -0.00855377，改善/退化/持平=12/18/0。
改善语义的 12 个 seeds 中，10 个至少有一个结构目标退化；平均 front partition Jaccard=0.000。
selected 均值 Δ：coupling=+0.0104397, cohesion=+5.89748, imbalance=-0.0621737, modularity=-0.0737834, k=-2。
平均非支配解数 II/III=99.97/99.70；4D HV=0.101702/0.109508；semantic–coupling Spearman 均值=0.762/0.517。

### xerces
完成 30 对，selected partition 相同 0 对。semantic loss 均值变化 +0.00309102，改善/退化/持平=12/18/0。
改善语义的 12 个 seeds 中，10 个至少有一个结构目标退化；平均 front partition Jaccard=0.000。
selected 均值 Δ：coupling=-0.000435179, cohesion=+0.314313, imbalance=-0.0232483, modularity=+0.00023544, k=-0.533333。
平均非支配解数 II/III=100.00/100.00；4D HV=0.0894104/0.0846925；semantic–coupling Spearman 均值=0.927/0.900。

## 初步解释与后续范围
三个系统 selected semantic loss 均值 Δ：{'jpetstore': 0.01003427633989441, 'daytrader': -0.008553771237377616, 'xerces': 0.0030910210061914226}。改善方向不一致。
全部配对中 selected partition 改变 90/90；front 的相同partition比例另见 Jaccard。
当前证据支持继续讨论算法敏感性，不支持直接宣称NSGA-III更优。本次按用户授权补齐至每系统30 seeds，没有扩大subject、目标或调参。
搜索候选分布的变化由 Pareto 重叠、objective ranges 和 HV 共同描述；selected solution 的语义改善及结构成本按同 seed 差值判断。目标相关性用各 front 的 Spearman 描述，不能据此推断因果或算法普遍优越。
本次30-seed扩展报告描述性指标，不新增统计检验，也不改变原论文结论。原10-seed作为先导结果单独保留。

## 限制与溯源
配对 baseline 已检查完成状态、10,000 evaluations、图 hash、历史 config snapshot hash、全部 Pareto 划分目标重算及选择器一致性。seed 0 的历史角色为 validation，其余为 formal；seeds 0–9为原pilot，10–29为本次新增。
当前配置与历史生成配置字节不同是已有的 reporting/layout migration；历史文件未修改。完整 BALANCE tie-break 对齐终稿；historical MAX-Q 仅作敏感性参考。详见 audit.md 与 pilot_manifest.json。
保留原始函数的目标计算与选择规则。算法差异包括默认 mating tournament 与 reference-direction survival/normalization；这些属于 NSGA-III 算法机制。
30 seeds 仍限于三个固定系统与同一组参数，不能证明算法普遍优越或直接重写原结论。

## 原pilot与新增seeds的方向稳定性

|系统|seed block|n|semantic loss Δ mean|Δ median|Better/Worse/Tie|
|---|---|---:|---:|---:|---|
|jpetstore|pilot_0_9|10|+0.00206787|-0.0038518|6/4/0|
|jpetstore|extension_10_29|20|+0.0140175|+0.0225286|8/12/0|
|jpetstore|all_0_29|30|+0.0100343|+0.0122284|14/16/0|
|daytrader|pilot_0_9|10|-0.00723295|+0.0148458|4/6/0|
|daytrader|extension_10_29|20|-0.00921418|+0.0144398|8/12/0|
|daytrader|all_0_29|30|-0.00855377|+0.0144398|12/18/0|
|xerces|pilot_0_9|10|+0.00363339|+0.00903653|3/7/0|
|xerces|extension_10_29|20|+0.00281984|+0.00114756|9/11/0|
|xerces|all_0_29|30|+0.00309102|+0.00287174|12/18/0|

原10-seed pilot目录保持不变；本目录seeds 0–9为相对符号链接，只复用而未重跑。新增60 runs最多2进程并发，原pilot串行，因此runtime只作描述。配置、目标、算子、预算及reference direction数组均与pilot一致。
