# 复算一个有限的预约与费用合同

在 Skill 目录运行，Python 3.10+，仅用标准库。外部目录请改用实际路径。输出必须是新文件。

```sh
python audit.py sample.json result.json
python audit.py sample.json partial.json --nodes 0
```

## Minimal

自编的软件校验练习 v1。hypothesis 检验文件复制能否保留数字文本，controls 用原文件逐字节比较。resources 为单节点 node 在 [0,2) 独占可用。time_cost 为每时间格 1 分，无固定费，总上限 2 分。parameters 要求 trials 等于 1。copy、compare 各一格，先后依次运行，期限 2。risks 在结果不一致时停止并保留两份记录。clearance 所涉数据为公开数字，不涉及敏感材料。

预期第一条得到 passes_model，开始时刻 0、1，费用 2。第二条因节点上限 0 无法判定排程，返回 unresolved。两次都只检查计划。

## 如何转录

- 顶层 case_id、contract 和 plans。统一时间零点和整数格，所有计价用同一最小货币整数单位。包括等待在内的所有时长向上取整时应另记误差，开闭区间先处理再转录。保留每项原始资料的 locator。脚本记录输入 SHA-256 供重跑校对。
- contract 含 locator、deadline、budget、domains、mandatory、resources。domains 是参数名到有限值数组，精确匹配类型和值。mandatory 列验证与对照等必做步骤。可选 obligations 对每个步骤指定 duration（固定时长）、after（必需直接前序）、allowed（允许的完整并发资源组合列表）。无此声明不能假定步骤名字相同就完成了相同工作。
- resources 为资源 ID 到 {windows,rate,locator}。windows 是整数半开区间数组，空数组表示无可用时间，缺字段表示未知。相接预订格视为连续。同一资源同一时刻最多执行一个步骤。rate 是每占用格费用。允许把两个计算槽分配为不同 ID。按日租、阶梯价或返工分支另列情景。可选 stock 为名称到总可支用量的整数映射。
- 每个候选有唯一 version、locator、parameters、steps、fixed_cost、demand 及 checks。无额外消耗时写空对象。每步记录 id、duration、after、uses、locator，可加 release（最早开始）与 due（最迟结束）。纯等待 uses 为空数组。中途可释放的资源需拆步。缺步骤与显式拒绝分开记录。
- checks 使用 sample.json 的七个维度名。每项含 state、reason、locator。由审查者依据证据标 verified、not_applicable、pending 或 blocked。工具不验证引文本身，也不签发许可。

## 如何读结果

有硬性矛盾记 blocked，仍展示 open_points。没有硬性矛盾但有待核项记 unresolved。只有已声明项目均满足时才返回 passes_model。资源费等于逐步时长乘以该步占用资源费率之和，再加固定成本。schedule 的 starts 与 reservations 供人工核对每一步。返回第一个可行排程，未优化完工时刻或总费用。

先将各步可占用的资源时段取并集，若总需求超过可用上界则给出差额证据。其余排程从前序关系出发，正向计算早界、反向计算晚界，逐步与预订窗口相交。对相同资源上时间重叠的两步，合法的非抢占式安排必有一步先完成。若某个次序连早界与晚界都无法相容，则排除此序，否则分支尝试。无冲突时重新按窗口、先后、互斥核对。没有直接的总量冲突时，搜索队列穷尽才报模型内不可行，默认每版 20,000 个节点，截断保留未决。大规模计划先分解独立资源群，启动并行或增加预算前须取得相应授权。循环依赖需回查原文。

缺少可比定价、连续变量、库存动态补货、长短交替班次或有不确定时长时，先在独立表中写清假设与情景，不把离散工具当作完整风险判断。若 JSON 结构损坏，先保留原方案与手工审查行，修复转录到新版本再跑。

