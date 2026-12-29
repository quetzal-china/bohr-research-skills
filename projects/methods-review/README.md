# Paired Unit Review · 研究方法与统计审查

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10%2B%20Stdlib-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+ Stdlib">
  <img src="https://img.shields.io/badge/Offline%20Tests-19%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="19 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS%20(12%20files)-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Design-Paired%20%26%20Independent%20Units-C85D3E?style=flat-square&labelColor=141413" alt="Paired & Independent Units">
</p>

> [!TIP]
> **核心亮点（Highlights）**
> - **杜绝伪重复统计放大**：在 6 部仪器 × 4 次读数的合成演示中，按独立仪器核算双侧符号检验 `p = 0.21875`，而误将 24 次技术读数当作独立单位会将 `p` 压缩至 `0.00154`——工具按实验单位聚合，防止错误显著性结论。
> - **公开算例复现**：完整复核 SCA 手册第 7.2 节鞋底磨损配对实验（均值差 `−0.410`、`t(9) = −3.349`、95% CI `[−0.687, −0.133]`），并明确区分均值检验与符号检验的不同研究问题。
> - **配对与独立两组双入口**：分别提供 [配对核算入口](skill/paired-audit.md) 与 [独立两组入口](skill/independent-audit.md)，核心运行仅依赖 Python 3.10+ 标准库（推断检验可选 SciPy）。

同一部仪器的四次读数提供了四条记录。判断处理前后是否有一致变化时，分母取决于设计中的独立单位。这个 Skill 将稿件中声称的样本量、分配方式、重复测量记录和统计分析对应起来，交付带原文位置、严重度及补证请求的审查单。它也核查具体任务要求的变量、样本量和结果报告。

[Agent 审查规范](skill/SKILL.md) · [配对核算工具](skill/paired-audit.md) · [独立两组核算入口](skill/independent-audit.md)

---

## 快速开始（Quickstart）

将 [skill/](skill/) 加载给 Agent，提供稿件、审查范围和可用的补充材料。对于有记录可核对的两条件配对数据，用 [核算工具](skill/paired-audit.md) 汇总。完整配对时，每个独立单位只贡献一个变化量。缺少独立抽样或分配证据、配对依据或数据时，报告缺口，暂缓推断。运行只依赖 Python 3.10+ 标准库。

```sh
PYTHONDONTWRITEBYTECODE=1 python examples/demo.py --out demo-output
PYTHONDONTWRITEBYTECODE=1 python examples/demo_independent.py --out demo-output/independent
PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -q -p no:cacheprovider
PYTHONDONTWRITEBYTECODE=1 python -B tools/pack_check.py --release
```

---

## 复核公开鞋底磨损实验

[SCA 手册第 7.2 节表 1](https://scausa.com/SCADocs/SCA_GSA.pdf#page=162) 给出 10 位穿用者的两种鞋底材料磨损量，材料随机分配给左右脚。[配对数据](examples/sole_wear.csv) 保留表中穿用者编号，以 `after` 表示 A、`before` 表示 B，仅用于编码 A−B，无时间先后含义。每人贡献一个差值。以下命令按原文配对 t 检验复核平均磨损差，推断需 SciPy。

```sh
python skill/scripts/audit_paired_units.py examples/sole_wear.csv --unit-evidence "SCA 7.2 Table 1 wearer" --repeat-evidence "Table 1 matched A minus B" --paired-t-evidence "SCA 7.2 paired t replay, independent wearers and approximately normal differences assumed"
```

复算均值差 `−0.410`，`t(9) = −3.349`，95% 置信区间 `[−0.687, −0.133]`，与手册所列精度一致。双侧 `p ≈ 0.00854`。若只核对差值的方向，2 正、8 负的双侧符号检验 `p = 0.109375`。后者不能用来判定原文的均值检验有误。应先查原文的研究目标和检验方法，再核算相应统计量。这里复现的是公开算例，独立性及差值分布仍依赖研究设计与模型假设。

---

## 合成工程演示

在六部假设独立的仪器上，各取处理前后四个对应读数。数值和仪器均为合成，用于展示同一检验在两种计数方式下的差别。

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python examples/demo.py --out demo-output
python -m pytest -q -p no:cacheprovider
python tools/pack_check.py --release
```

输出包括测量 CSV、逐单位核算 CSV 与结构化审查 JSON。技术读数相关造成的无效结果只用于敏感性说明。该案例不测量 Agent 的质量或效率增益，不能代替独立研究复核。

| 核算单位 | 变化数 | 正向 | 负向 | 双侧符号检验 p |
| --- | ---: | ---: | ---: | ---: |
| 独立仪器 | 6 | 5 | 1 | 0.21875 |
| 技术读数（独立假设失效） | 24 | 20 | 4 | 0.0015438795 |

实际审稿应索取分配或抽样记录、仪器与读数配对表、缺失或排除记录、原模型及推断输出。若无法判断单位是否独立，先核对稿件所报样本量与已知单位，并将推断列为待复核。

---

## 独立两组

独立组须使用单独的 [核算入口](skill/independent-audit.md)，提供独立单位与分组依据，组间没有配对关系。每个独立单位的技术重复先取均值，随后计算各组 `n`、均值、组间差、标准误和自由度。仅在适用条件有据时调用可选 SciPy 计算 Welch 区间和 p 值。

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python examples/demo_independent.py --out demo-output/independent
```

该合成演示对照组 4 个独立单位、试验组 5 个独立单位，组间均值差为 `+3.1 mV`。两组重复读数数目不同，依旧每单位等权。计算输出保留逐单位核算表。

---

## 验证清单（Verification）

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 离线回归测试 | `python -B -m pytest -p no:cacheprovider -q` | `19 passed`（覆盖配对实验单位聚合、独立两组核算与 SCA 公开算例复现） |
| Skill 打包规范检查 | `python -B tools/pack_check.py` | `PACK_CHECK PASS`（12 UTF-8 files, 43,228 bytes / 42.2 KB） |
| 合成工程演示 | `python examples/demo.py --out demo-output` | 输出测量 CSV、逐单位核算表与结构化审查 JSON |
