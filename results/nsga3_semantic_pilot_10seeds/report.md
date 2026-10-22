# NSGA-III 四目标 pilot 分析

完成配对数：30/30；每系统最多 10 seeds（0–9）。结果仅用于探索性验证，未进行显著性检验。

Δ = NSGA-III − NSGA-II；std 为样本标准差（ddof=1）。k 无预设优劣方向。历史 runtime 不构成受控性能比较。

|系统|指标|n|NSGA-II mean|NSGA-III mean|Δ mean|Better/Worse/Tie|
|---|---|---:|---:|---:|---:|---|
|jpetstore|coupling|10|0.262222|0.274074|+0.0118519|0/7/3|
|jpetstore|cohesion|10|5.06893|4.9|-0.168929|3/6/1|
|jpetstore|imbalance|10|0.136829|0|-0.136829|9/0/1|
|jpetstore|f_semantic|10|0.520447|0.522515|+0.00206787|6/4/0|
|jpetstore|semantic_retention|10|0.479553|0.477485|-0.00206787|6/4/0|
|jpetstore|modularity|10|0.434489|0.429652|-0.00483737|1/9/0|
|jpetstore|k|10|4|4|+0|无方向 / tie=10|
|jpetstore|runtime_seconds|10|7.75893|8.38196|+0.623024|0/10/0|
|daytrader|coupling|10|0.450231|0.453183|+0.00295203|7/3/0|
|daytrader|cohesion|10|7.46633|11.5416|+4.07522|5/5/0|
|daytrader|imbalance|10|0.674182|0.586654|-0.087528|6/4/0|
|daytrader|f_semantic|10|0.613318|0.606085|-0.00723295|4/6/0|
|daytrader|semantic_retention|10|0.386682|0.393915|+0.00723295|4/6/0|
|daytrader|modularity|10|0.270394|0.176773|-0.0936201|2/8/0|
|daytrader|k|10|8.9|7|-1.9|无方向 / tie=2|
|daytrader|runtime_seconds|10|10.6087|10.3948|-0.213888|7/3/0|
|xerces|coupling|10|0.239609|0.235862|-0.00374694|7/3/0|
|xerces|cohesion|10|4.16966|4.30658|+0.136921|6/4/0|
|xerces|imbalance|10|1.20821|1.19098|-0.0172226|6/4/0|
|xerces|f_semantic|10|0.41656|0.420194|+0.00363339|3/7/0|
|xerces|semantic_retention|10|0.58344|0.579806|-0.00363339|3/7/0|
|xerces|modularity|10|0.633649|0.636484|+0.00283525|6/4/0|
|xerces|k|10|28.7|28.2|-0.5|无方向 / tie=4|
|xerces|runtime_seconds|10|73.9257|91.9367|+18.011|0/10/0|

完整 mean/median/std、逐 seed 差值见 selected_summary.csv、paired_deltas.csv。Pareto objective ranges、HV 和相关性见 pareto_per_seed.csv 与 pareto_summary.csv。

4D HV 使用原理论 3D bounds 加 semantic [0,1]，统一 reference point=(1.1,1.1,1.1,1.1)；复用现有 HV 实现，不使用每次 front 的经验范围归一化。

## 各系统观察

### jpetstore
完成 10 对，selected partition 相同 0 对。semantic loss 均值变化 +0.00206787，改善/退化/持平=6/4/0。
改善语义的 6 个 seeds 中，5 个至少有一个结构目标退化；平均 front partition Jaccard=0.047。
selected 均值 Δ：coupling=+0.0118519, cohesion=-0.168929, imbalance=-0.136829, modularity=-0.00483737, k=+0。
平均非支配解数 II/III=100.00/100.00；4D HV=0.283824/0.283191；semantic–coupling Spearman 均值=0.278/-0.004。

### daytrader
完成 10 对，selected partition 相同 0 对。semantic loss 均值变化 -0.00723295，改善/退化/持平=4/6/0。
改善语义的 4 个 seeds 中，3 个至少有一个结构目标退化；平均 front partition Jaccard=0.001。
selected 均值 Δ：coupling=+0.00295203, cohesion=+4.07522, imbalance=-0.087528, modularity=-0.0936201, k=-1.9。
平均非支配解数 II/III=99.90/99.60；4D HV=0.10328/0.0992345；semantic–coupling Spearman 均值=0.710/0.531。

### xerces
完成 10 对，selected partition 相同 0 对。semantic loss 均值变化 +0.00363339，改善/退化/持平=3/7/0。
改善语义的 3 个 seeds 中，2 个至少有一个结构目标退化；平均 front partition Jaccard=0.001。
selected 均值 Δ：coupling=-0.00374694, cohesion=+0.136921, imbalance=-0.0172226, modularity=+0.00283525, k=-0.5。
平均非支配解数 II/III=100.00/100.00；4D HV=0.092822/0.0840735；semantic–coupling Spearman 均值=0.917/0.909。

## 初步解释与后续范围
三个系统 selected semantic loss 均值 Δ：{'jpetstore': 0.0020678714054528035, 'daytrader': -0.007232947780713516, 'xerces': 0.003633392940398117}。改善方向不一致。
全部配对中 selected partition 改变 30/30；front 的相同partition比例另见 Jaccard。
当前证据支持继续讨论算法敏感性，不支持直接宣称NSGA-III更优。建议会议先审查效应大小、方向与结构代价，再决定是否有必要扩展到每系统30 seeds；本次不自动扩展。
搜索候选分布的变化由 Pareto 重叠、objective ranges 和 HV 共同描述；selected solution 的语义改善及结构成本按同 seed 差值判断。目标相关性用各 front 的 Spearman 描述，不能据此推断因果或算法普遍优越。
本次不报告显著性检验，也不自动扩展 seeds。若后续扩大，应固定此配置并结合系统间方向差异决定，保留 10-seed pilot 的探索性性质。

## 限制与溯源
配对 baseline 已检查完成状态、10,000 evaluations、图 hash、历史 config snapshot hash、全部 Pareto 划分目标重算及选择器一致性。seed 0 的历史角色为 validation，其余为 formal；不将此子集伪称为随机抽样。
当前配置与历史生成配置字节不同是已有的 reporting/layout migration；历史文件未修改。完整 BALANCE tie-break 对齐终稿；historical MAX-Q 仅作敏感性参考。详见 audit.md 与 pilot_manifest.json。
保留原始函数的目标计算与选择规则。算法差异包括默认 mating tournament 与 reference-direction survival/normalization；这些属于 NSGA-III 算法机制。
10 seeds 不能证明算法普遍优越或重写原结论；是否扩展应结合各系统效应大小和一致性，而非仅比较 HV。
