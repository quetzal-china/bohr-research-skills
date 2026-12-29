---
name: bounded-experiment-parameters
description: Optimize experimental parameters over finite, source-backed feasible grids with direct input inspection, line-item cost-response tradeoffs, conservative uncertainty bounds, sensitivity checks, and contract verification.
---

# 实验参数优化建议（有界可行域与成本-响应权衡）

适用于统计实验设计、数值分析、软件性能或组织方明确给定的有界实验参数优化任务（含候选方案对比、资源/预算/机时约束、安全阈值与验证规划）。全部脚本仅依赖 Python 3.10+ 标准库（可选 `pymupdf`/`pdftotext`），完全离线运行。

**契约优先原则**：先读 `/input/case.json`、`/input/task.md` 与原始材料，以题目原始 `output_contract` 与 `case_id` 为唯一交付边界。若任务超出支持范围或缺少必要约束依据，如实按原契约回报状态与边界，绝不编造参数值、设备报价、安全审批或未测响应。尽早在 `/app/output/result.json` 保存含 `case_id`、原契约全部键与 `partial` 状态的检查点，再逐步补齐。

## 3 步轻量化执行流

1. **一步直查约束、候选版本与预算表（Direct-Input Inspector）**
   - 直接扫描输入目录，识别版本化候选方案、离散参数网格、资源/单价/机时预约表与安全/互斥约束线索：
     ```sh
     python /skills/weekly-skill/scripts/inspect_param_inputs.py --materials /input/materials --out /app/work/inspect.json
     ```
   - 重述可检验假设与基线对照，列明自变量、固定条件、对照组、响应指标单位与通过阈值；**严格区分材料事实、规划假设、算术推导值与待确认项**，每项附文件/页/表行/JSON Pointer 定位。
2. **可行域枚举、成本明细核算与敏感性复核（可选 `optimize.py`）**
   - 仅枚举题目明确支持的有限参数取值；用显式规则记录互斥/禁用组合与耦合约束。**先按单价×数量/工时逐项核算明细（含准备、重复次数、对照与验证开销），再汇总总成本**，确保所有单位统一。
   - 若需确定性网格枚举、保守区间门控与 Pareto 前沿计算，按 [references/CONTRACT.md](references/CONTRACT.md) 构造输入并运行：
     ```sh
     python /skills/weekly-skill/scripts/optimize.py /app/work/normalized-input.json /app/work/audit.json
     ```
   - 审查被拒/禁用/缺失点、推荐点、Pareto 前沿与基线差异（以原单位给出精确差值）。若推荐依赖规划假设，在收紧预算或放宽响应误差区间下重跑同网格并报告决策翻转点；无可行解时明确回报无解并给出最小成本放宽/确认路径。
3. **一步契约与界限自检（Direct-Output Auditor）**
   - 写入最终 `/app/output/result.json` 后运行确定性审计，校验契约、严格 JSON、零占位符、参数上下限、Pareto 安全裕度与预算敏感性；若退出码为 1，按 `fix_items` 一轮修复：
     ```sh
     python /skills/weekly-skill/scripts/pareto_sensitivity.py --input /app/work/candidates.json --out /app/work/pareto.json
     python /skills/weekly-skill/scripts/audit_output.py --case /input/case.json --output /app/output/result.json
     ```

## 核心反误判红线

- **保守端点判可行**：有不确定区间时，必须用最不利端点（保守端点）校验响应阈值与资源上限，严禁仅看均值放行临界点；仅在部分网格有观测的候选点必须标为 `provisional`。
- **规划不冒充实测**：清晰标注哪些计算已实际执行、哪些实验/验证为拟执行计划；规划场景绝不宣称为真实实验室实测、正式供应商报价或已通过安全审批。
- **可证伪与专家确认**：写明数值容差、停止判据、风险触发器、回退/降级步骤、安全与设备专家确认项，以及何种观测结果将证伪当前推荐。

本地公开数值积分示例：`python scripts/../examples/demo.py --out /tmp/demo`。详细失效模式核对表与权衡决策矩阵见 [references/RUBRIC_AND_CHECKLIST.md](references/RUBRIC_AND_CHECKLIST.md)。
