# NSGA-III 四目标扩展至30 seeds

本次在原独立实验分支上补跑三个系统seeds 10–29，共60个新runs；复用原10-seed pilot的seeds 0–9，形成每系统30、总计90个配对结果。原pilot目录及历史Stage2/3 MAX-Q、BALANCE、Pareto fronts均不覆盖。

配置：configs/experiments/07_nsga3_semantic_30seeds.yml。科学设置逐项与06配置比较，要求population=100、generations=100、实际evaluations=10000、四目标/算子/初始化/约束/BALANCE与reference directions不变；energy reference array与pilot逐字节hash一致。运行并发最多2个独立Python进程（18核/48GB），原pilot串行，runtime因此只作为描述。

实现复用06 runner和analyzer，仅在内存设置独立CONFIG/CFG/OUT；原06文件不改动。新结果保存在results/nsga3_semantic_30seeds。seeds 0–9使用相对符号链接读取原pilot，保持原run metadata、config和结果hash，不声称它们是本次新运行。

在同一worktree仓库根目录使用现有.venv：

```sh
.venv/bin/python experiments/07_nsga3_semantic_30seeds/run.py --prepare
.venv/bin/python experiments/07_nsga3_semantic_30seeds/run.py --subject jpetstore --seed 10
.venv/bin/python experiments/07_nsga3_semantic_30seeds/run.py --all
.venv/bin/python experiments/07_nsga3_semantic_30seeds/analyze.py
.venv/bin/python experiments/07_nsga3_semantic_30seeds/verify.py
```

--all只补seeds 10–29，已completed结果重新验证后跳过；不完整目录拒绝覆盖。单seed CLI限定10–29。优化前审计全部90份历史NSGA-II baseline，并独立导出BALANCE selected。每个worker保留driver_logs日志，完整run目录含progress/error/status、population、Pareto、partition、selected和metadata。

analyze.py生成全部30-seed配对结果，另保存seed_block_sensitivity.csv，分别汇总原0–9、新10–29及全部0–29。mean、median、sample std、B/W/T、结构代价、Pareto ranges、3D/4D HV、partition overlap及Spearman定义与原pilot相同；不新增显著性检验。原pilot报告与汇总不改动。

pilot_manifest.json为复用runner产生的本次30-seed配置/输入/环境/基线溯源；extension_manifest.json记录原pilot引用和并发差异。completion_manifest.json由verify.py在完整运行后生成，验证90个runs、原pilot完整性及历史文件未变。
