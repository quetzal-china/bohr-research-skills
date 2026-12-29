# 方案可行性评估 · 方案能按时做完吗？

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10%2B%20Stdlib-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+ Stdlib">
  <img src="https://img.shields.io/badge/Offline%20Tests-23%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="23 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS%20(12%20files)-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Benchmark-FT06%20Exact%20%2B%20300%20Grid%20Cases-C85D3E?style=flat-square&labelColor=141413" alt="FT06 Exact + 300 Grid Cases">
</p>

> [!TIP]
> **核心亮点（Highlights）**
> - **预算 × 排期 × 误差三维联审**：在同一合同约束下穷举对照 A/B/C 三套方案，精准识别“预算合格却排不下”（方案 A）与“能完工却超预算”（方案 B），定位唯一可行方案 C 并附全量占用时段表。
> - **精确排程与公开基准校验**：在 [Fisher–Thompson FT06](https://github.com/tamy0612/JSPLIB/blob/master/instances/ft06) 公开车间调度实例上穷尽期限 `54` 证明无解，在 `55` 给出可回验的完整 36 步最优排程，并与 300 个小型构造排程的整数网格穷举核对。
> - **零依赖与输入哈希防篡改**：纯 Python 3.10+ 标准库离线复算，`recomputed.json` 记录输入文件哈希并显式区分“严格无解”与“搜索未完成 / `open_points`”。

一份价格合格的计划可能排不下。改用外部资源后，排得下的方案又可能超预算。这个工具用同一目标复查多个版本，保留每个拒绝理由、待确认项和能实际对表的占用时段。

[审查流程](skill/SKILL.md) · [数据格式与边界](skill/METHOD.md) · [三版教学合同](examples/CONTRACT.md)

---

## 快速开始（Quickstart）

Python 3.10+，仅用标准库。测试另需 `pytest`。离线运行，演示不会预订任何设备或使用外部账户。需要保存报告时请指定新目录。

```sh
python examples/demo.py
python examples/demo.py --out run
python skill/audit.py run/plans.json run/recomputed.json
python tools/pack_check.py
python -B -m pytest -p no:cacheprovider -q
```

先看 `run/review.json` 的 `blockers` 和 `schedule`，再回到 `run/plans.json` 对照输入。`numerical.json` 记录实际算出的误差，`benchmark.json` 记录 FT06 排程。`recomputed.json` 另含输入文件哈希。

---

## 一个可以复查的决策

积分练习保留 512 等分对照与独立验证。以 [NIST DLMF 3.12.1](https://dlmf.nist.gov/3.12.E1) 的 π 数字复算，512 等分的实测绝对差约 `3.18×10⁻⁷`，低于 `10⁻⁶`，但规定的保守上界约为 `1.27×10⁻⁶`。按此项单独验收会越过合同的证明要求。主方案 1024 格的两项都通过。

| 方案 | 对照占用 | 总成本 / 上限 | 判定与依据 |
|---|---|---:|---|
| A | 主节点 | 12 / 14 | 主节点需要 8 格，只有 7 格，不能排入 |
| B | 外部节点 | 20 / 14 | 可在时刻 8 完工，费用超出 6 |
| C | 备用节点 | 14 / 14 | 时刻 8 完工，满足演示合同，费用无余量 |

C 只改变一个资源指派。准备 `[0,2)`，主计算 `[2,6)`，对照 `[2,4)`，复核 `[6,8)`。三版穷举证明在该合同的三种选择中，C 是唯一通过者。合同的预约窗口、耗时和费用是自编约束，积分数值来自运行。没有据此估计实际实验室费用和用时。

---

## 独立验证排程

[Fisher–Thompson FT06](https://people.brunel.ac.uk/~mastjjb/jeb/orlib/files/jobshop1.txt) 的六组公开工序来自 OR-Library 的 `ft06` 区段，第 173–178 行。随附 [工序数字](examples/ft06.txt) 每行由六对“资源编号、时长”组成。可与 [JSPLIB 原表](https://github.com/tamy0612/JSPLIB/blob/master/instances/ft06) 和 [最优值索引](https://github.com/tamy0612/JSPLIB/blob/master/instances.json) 比较。

同一个输入的最长任务链为 47，最忙的机器为 43。这两个下界都无法排除期限 54。加入逐步互斥与依赖后，求解器穷尽 54 的分支，无解；在 55 得到完整的 36 步安排并回验，与公开最优值相符。测试还用独立整数网格穷举比较 300 个小型构造排程，含共享节点、等待和预约缺口。此处核验算法，未将基准冒充科研工作流成效。

范围限定在软件、教学计算和低风险物理测量。判定依赖审查者的证据、合同完整性与转录正确性。输入有缺口时查 `open_points`，不能把解算成功等同于审批通过。

---

## 验证清单（Verification）

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 离线回归测试 | `python -B -m pytest -p no:cacheprovider -q` | `23 passed`（含 FT06 54 无解 / 55 最优校验与 300 构造排程穷举比对） |
| Skill 打包规范检查 | `python -B tools/pack_check.py` | `PACK_CHECK PASS`（12 UTF-8 files, 52,250 bytes / 51.0 KB） |
| 离线完整重放 | `python examples/demo.py` | 纯 Python 3.10+ 标准库输出合同审查、误差核算与排程复算 |
