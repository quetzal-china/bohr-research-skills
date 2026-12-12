# 实验参数约束优化

玻尔 AI 产品挑战赛 12 月赛「实验参数优化建议」的本地 Skill 候选。公开题目说明要求三组固定案例，官方辅助工具拉取的公开包未返回固定案例数据。当前覆盖安全的统计设计、非危险数值实验和通用软件性能场景，正式案例的领域与输出契约仍待平台验证。2026-12-12 公开题榜返回 31 条，30 条非零，前三为 76.67 / 76 / 75.67。[本期赛题清单](https://play.bohrium.com/competition/bohr-product?edition=2026-12) · [题目指南](https://play.bohrium.com/challenge/challenge-ec02b694/guide) · [公开题榜接口](https://play.bohrium.com/api/leaderboard?challenge_id=challenge-ec02b694)

先统一响应单位与测量方法，再录入参数、资源预算、估计区间及来源。引擎枚举每个设置，排除冲突与超限候选，显示 Pareto 前沿，按主响应的保守端点排序。资源缺值或估计缺失会留在审计里。可修改预算或区间运行第二次，观察结论是否改变。

## 本地运行

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python skill/examples/demo.py --out demo-output
python skill/scripts/optimize.py demo-output/spec.json demo-output/replay.json
python -m unittest discover -s tests -v
python tools/pack_check.py --zip skill-local.zip
```

Python 3.10+，无第三方依赖。示例计算十个求积设置，并把选中结果与闭式公式比对。33 次调用限额选中中点法 32 个面板，16 次限额则选中 16 个面板。具体约束、审计原因、同分和 Pareto 集均记录在 JSON 中。

提交目录以 `skill/` 为根。使用方法见 [SKILL.md](skill/SKILL.md)，内部输入与审计字段见 [契约](skill/references/CONTRACT.md)。打包脚本生成的 ZIP 用于本地核验。包内 `GITHUB_URL.txt` 指向计划发布位置，公开可达性待核实。平台评分和提交尚未执行。
