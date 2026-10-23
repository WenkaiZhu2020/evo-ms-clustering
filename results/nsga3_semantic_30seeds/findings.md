# 30-seed结果简要复核

新增60 runs，复用原pilot30 runs，共90 runs；每系统30个匹配seeds。科学配置及reference directions未变，不重新运行NSGA-II。

补齐后仍没有系统间一致的selected semantic loss改善。三个系统的配对差值中位数均为正，DayTrader的平均改善由部分较大改善贡献，不能解释为多数seeds改善。

|系统|semantic loss II mean|III mean|Δ mean|配对Δ median|B/W/T|
|---|---:|---:|---:|---:|---|
|jpetstore|0.515868|0.525903|+0.010034|+0.012228|14/16/0|
|daytrader|0.619840|0.611286|-0.008554|+0.014440|12/18/0|
|xerces|0.414628|0.417719|+0.003091|+0.002872|12/18/0|

全部90/90 selected partitions不同。DayTrader的平均4D HV从0.101702增至0.109508，改变了10-seed时HV下降的初步观察；JPetStore基本持平，Xerces-J下降。三系统projected 3D HV亦分别显示JPetStore下降、DayTrader略升、Xerces-J下降。

语义/coupling的front Spearman均值：JPetStore 0.348→0.024；DayTrader 0.762→0.517；Xerces-J 0.927→0.900。强相关在Xerces-J保留，但不能推广到全部系统。

结构均值变化：JPetStore imbalance改善但coupling/cohesion/modularity退化；DayTrader cohesion与imbalance改善、coupling与modularity退化；Xerces-J结构均值小幅改善、semantic loss略退化。具体方向次数和分布见selected_summary.csv。

未增加统计检验，不宣称算法显著优越；runtime混合了原串行与新增最多2进程并发，不能作受控速度结论。全部原始文件、配置、环境与hash已保存。
