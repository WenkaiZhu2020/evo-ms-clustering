# Stage 3 实现核查（编码前已在会话输出）

原工作树：stage3-Declaration+Method-Body；仅 issues/issues.md 未提交删除。独立 worktree 从 HEAD 创建，分支 experiment/nsga3-semantic-10seeds；原工作树不动。

- 入口：experiments/05_stage3_declaration_method_body/run.py、run_robustness.py；测试 tests/test_stage3_*.py。参数来自 05 YAML + 02_stage2_nsga_structure_only.yml。
- 输入：data/extracted/{jpetstore,daytrader,xerces-j}/{class_nodes,structural_dependencies}.csv。load_raw_extracted_subject 排除 SSA，build_raw_edges 删除自环、无向端点排序、按 type/call 汇总，raw_weight=type_weight+call_weight（提取阶段已赋依赖权重）。24/53/814 classes。
- G_sem：data/semantic_graphs/declaration_method_body/{jpetstore,daytrader,xerces}/semantic_edges.csv；模型 nomic-ai/nomic-embed-code revision 9a0457648f060c4279d4a3982d2d27a4df6fac59，last-token/L2，top-3 cosine、OR 对称化，class_id 字典序打破 tie，无自环、无阈值。本实验仅加载已有图，不推理、不融合。
- objectives.py：coupling=W_external/W_total，min，[0,1]；cohesion=mean_c(2W_internal(c)/(n_c(n_c−1)))，singleton=0，max，非负且不限定 [0,1]；imbalance=std_population(n_c)/mean(n_c)，min，非负、依赖 n/k。三个结构目标直接用 G_raw。
- semantic_objective.py：1−W_sem,in/W_sem,total，min，[0,1]；空图 pipeline 拒绝。stage3_problem.py F=(coupling,−cohesion,imbalance,f_semantic)。搜索无额外手动缩放；NSGA-III 自带 survival normalization。HV 另用 frozen theoretical bounds。
- problem.py：整数 label vector，一类一项、canonical relabel；LabelVectorSampling 注入结构 seed 后随机补齐；UniformLabelCrossover p=.9、mask=.5；LabelReassignmentMutation 个体 p=1，变量概率为 pymoo 默认 min(.5,1/n_var)，可选择已有或新簇；CanonicalLabelRepair 修复。eliminate_duplicates=True。100 population、100 generations，pymoo minimize(seed=seed)，不保存 history。
- initialization.py：固定 raw Leiden、fractions .005/.01/.02/.05 每档5个扰动、Leiden k offsets −10/0/+10 和 sqrt grouping，再随机补齐；不重新运行 Leiden。
- 约束：最大簇比例≤.4、k≥2；无额外 k 上限（自然 k≤n），singleton 比例仅诊断。repair 拆超大簇、确保至少两簇。
- run.py:_project_front：最终4D front→3D nondominance→精确目标三元组去重，stable solution_id survivor。
- selection.py：reference Qmax 为当前投影候选最大 weighted modularity（不是 Leiden Q）。band=(Qmax−Q)/abs(Qmax)≤.05+1e−12；若 abs(Qmax)≤1e−12，分母用1。选择 key=(imbalance,−Q,coupling,solution_id,canonical_labels)。YAML 描述的 tie-break 与此不一致；保留实际代码，不修正历史。
- posthoc：partition_ops.partition_metrics_row 提供 Q/k/max cluster/singletons 等，selected 的四目标直接重算。
- 历史结果 seed 0 位于 validation，1–29 位于 formal；配置 seeds.source 文字写1–29而列表含0，此处明确采用0–9，非随机抽样。
- 当前 YAML hash 与历史 snapshot 不同，已有 provenance 说明 reporting/layout migration。prepare 验证历史每份快照 hash、图 hash、budget、所有保存 partition objectives 和 selected rule，不修改历史。
- NSGA-III reference dirs：energy，4维100点，固定seed=1，实际数组及hash保存；Das–Dennis H=6为84点、H=7为120点，故不用调整population。无调优。NSGA-III 默认 tournament（constraint/随机）与 NSGA-II rank/crowding tournament 不同，属算法变化。
- 预算以实际 evaluator.n_eval=10000 强制检查；失败不计成功。串行运行，runtime 包含初始化/搜索/输出但不含最终独立验证，与历史计时不能作受控速度结论。
- 进一步发现：seed 0 validation 目录缺失 config_snapshot.yml；使用同系统 seed 1 的历史生成快照，并要求 SHA256 与 seed 0 metadata 的 config_sha256 严格匹配。此为读取替代溯源，不补写、不修改历史文件。

## 实质选择规则不一致（待用户确定比较口径）

历史 selected JSON 的 selection_rule 为 highest_weighted_modularity_among_feasible_pareto_solutions。当前规则在 commit dda282bdeff84a5e9996dee5e63ee31d3f5f9039（2026-07-19，stage2: adopt modularity-band operating profiles）改为 5% Q band 中最低 imbalance。3828224 的 shared selector 可验证历史 highest-Q 规则及其 tie-break。

例如 JPetStore seed 0：历史 seed0_solution000，Q=.44206980643194654、imbalance=.20412414523193148、f_semantic=.5122600685375185；当前同一 front 选择 seed0_solution004，Q=.4280993750952602、imbalance=.11785113019775793、f_semantic=.4862695604791091。

若直接比较历史 selected 与当前新 selected，将同时改变算法和选择规则。因此 run/analyze 已设置显式阻断；尚未启动 smoke/pilot。会话已请求用户选择：两算法均当前规则（独立重选历史 front、不重跑优化、不改历史），或均历史规则，或暂停审查。此处阻断来自用户“唯一主要变量应为优化算法”及“不得擅改选择规则”的要求，不是工具审批。

## 2026-10-23 用户确认后的统一口径（取代前述“待确认”状态）

已只读核查终稿PDF §3.9.2、§4.5及附录C/E：论文最终Stage 2/3均以BALANCE为主，历史runtime MAX-Q仅为参考。6222ebf与2e0fcff建立/明确最终operating_preference_analysis权威层；不是新改写论文结论。

用户已授权完整BALANCE及cohesion tie-break。共享selection.py仅插入-cohesion于solution_id前，90/90历史Stage3 BALANCE选择一致。配对baseline来自历史四目标NSGA-II front并在独立baseline_balance目录导出，与最终authority逐项验证，旧MAX-Q/旧BALANCE不改动。

当前运行参数使用pilot_manifest.json/pilot_config_snapshot.yml；旧manifest.json保留为前期审计证据。首个preflight JSON NaN错误发生在搜索前，已将不可用posthoc metrics导出null；保持四目标有限值检查。完整smoke seed0已通过10000 evaluations，100个最终population候选均feasible。smoke作为首个pilot run，不额外增加seed数。

## 最终完成状态

已完成三个系统各0–9共30个NSGA-III runs（smoke计入其中），实际优化评价共300000；每run最终100个population候选均feasible且四维目标有限。所有front/selected独立验证通过，无失败搜索或超时，未扩展到每系统30 seeds。

42项测试通过，包括cohesion tie-break及90/90历史BALANCE回归。completion_manifest.json保存逐run artifact hashes与汇总文件hash，historical_integrity.json确认原实验代码、输入、历史Stage1/2/3结果无改动及BALANCE权威输出18/18 hash一致。新增共享代码只有用户授权的cohesion tie-break一行。当前分析读取历史四目标NSGA-II fronts及独立BALANCE导出，不重新优化baseline。

结果：30/30 selected partitions改变；语义改善方向不一致；三系统平均4D HV均略降；Xerces-J front中的语义/coupling强相关保留，DayTrader减弱，JPetStore近零。具体数值以report.md及逐seed CSV为准。没有显著性或普遍优越性宣称。
