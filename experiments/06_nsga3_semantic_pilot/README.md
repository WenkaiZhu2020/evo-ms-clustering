# NSGA-III 四目标 10-seed pilot

在 experiment/nsga3-semantic-10seeds 独立分支/worktree运行；新增输出全部在 results/nsga3_semantic_pilot_10seeds/。历史 MAX-Q、dissertation BALANCE、Stage 2/3 frozen fronts 均不覆盖。

统一选择规则为 dissertation §3.9.2：3D projected feasible front，当前 front-best Q 的相对损失≤.05+1e-12，依次 minimum imbalance、maximum Q、minimum coupling、maximum cohesion、solution_id。共享 selector 仅补齐 cohesion tie-break；90/90 历史 Stage 3 BALANCE 选择不变。两算法都用该规则，语义不参与选择。

NSGA3 复用 Stage 3 problem/objectives/initialization/label encoding/crossover/mutation/repair/constraints/front projection/report validation。100 population、100 generations、10000 actual evaluations；100×4 energy reference directions，固定 direction seed=1，数组与hash保留，不做调优。NSGA3默认mating与reference-direction survival属于算法差异。

Python 3.13.7；关键数值依赖与历史一致，实际环境锁见 requirements-lock.txt。无需model inference或重建图。

在本目录所属仓库根运行：

```sh
.venv/bin/python experiments/06_nsga3_semantic_pilot/run.py --prepare
.venv/bin/python experiments/06_nsga3_semantic_pilot/run.py --subject jpetstore --seed 0
.venv/bin/python experiments/06_nsga3_semantic_pilot/run.py --all
.venv/bin/python experiments/06_nsga3_semantic_pilot/analyze.py
```

第一条验证并固定溯源。第二条是实际通过的smoke入口；smoke使用完整配置并计入JPetStore的10 runs。第三条按subject/seed串行运行0–9，已完成run独立验证后跳过；不完整目录拒绝覆盖。第四条重新汇总CSV及report.md，只有验证通过的completed配对进入结果。

```sh
.venv/bin/python -m pytest tests/test_nsga3_pilot.py tests/test_stage2_robustness.py tests/test_stage3_objective.py tests/test_stage3_semantic_objective.py tests/test_stage3_reproducibility.py -q
```

实验文件：

- pilot_manifest.json、pilot_config_snapshot.yml、subject_seed_manifest.csv：当前统一BALANCE运行契约；manifest.json/config_snapshot.yml为前期只读审计留下的旧契约，保留作历史，不作为当前实验参数。
- baseline_balance/{subject}/seed_XX/selected_solution.json：从历史4D front/partition重算并与论文最终BALANCE authority逐项核对的独立selected结果，不重新优化。
- {subject}/seed_XX/：完整4D front、partition labels、3D projected front、posthoc、selected、final population、config、metadata、Spearman、status、progress/run/error日志。
- selected_per_seed.csv / selected_summary.csv / paired_deltas.csv：各指标mean/median/sample std、III−II及按方向的Better/Worse/Tie（k无优劣方向）。
- selected_pair_comparison.csv：partition equality、ARI/NMI及语义改善伴随结构退化情况。
- pareto_per_seed.csv / pareto_summary.csv / pareto_pair_comparison.csv：ND数、unique objective数、ranges、HV、Spearman和partition Jaccard。
- smoke_validation.json、tests_balance.xml、tests_balance.log：smoke及42项测试证据。

HV复用现有工具。4D用原3D理论bounds加semantic[0,1]，统一reference=(1.1,1.1,1.1,1.1)；不按单run经验范围归一化。Runtime包含初始化/搜索/输出，不含末尾独立验证；另保存search_seconds。历史runtime不是本次同环境受控速度基准。

seed0历史角色为validation、1–9为formal；seed0缺少单run config snapshot，以同系统seed1历史snapshot与seed0记录的SHA256严格匹配。最终报告的5% BALANCE早已存在，原始MAX-Q仅作选择敏感性参考；不得混用两个selected口径。

初次准备时不可用的posthoc reference metrics为NaN，现导出为JSON null，四个objective仍严格验证有限值；该preflight错误日志保留在smoke.log，没有失败搜索计为成功。报告为探索性10-seed分析，不作显著性宣称，不自动扩展30 seeds。
