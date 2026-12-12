# Citation Evidence Review · 引用与事实核验

将稿件中的断言与来源文本逐条配对，对照人群、端点、比较条件、基准期、数值和不确定性。审查结论包含严重度、可查定位和作者下一步动作。复核脚本会标出旧版本引文、重复出现的短摘录和未能读取的来源。

## 使用

将 [skill/](skill/) 添加到支持 Agent Skill 的客户端，提供稿件、参考文献材料和审查范围。可选提供审稿意见编号和修订版本；同一条意见中的多个要求分别核对。先看审查报告的待补证项，再根据修改建议返修。文件位置、状态和具体案例字段遵循用户指定的交付契约。

Python 3.10+ 可运行定位工具，运行时只依赖标准库。 [定位工具说明](skill/anchor-verification.md)

## 公开演示

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python examples/demo.py --out ./demo-output
python -m pytest -q -p no:cacheprovider
python tools/pack_check.py --release
```

演示从公开的 NASA 和 NOAA 原文短摘录回放三项人工审查记录，覆盖直接支持、基准期差异和早期来源无法证明后续不确定性。快照和实际命中报告保存在指定目录。源材料、审查结论及示例用途写在脚本中，未量化真实用户效果或官方分数。 [NASA 2024 年报告](https://science.nasa.gov/svs/2024-is-the-warmest-year-on-record-101/) · [NOAA 2024 年报告](https://www.noaa.gov/news/2024-was-worlds-warmest-year-on-record) · [NASA 温度指标](https://science.nasa.gov/earth/explore/earth-indicators/global-temperature/)

定位脚本只核验已提供的 UTF-8 快照，语义判定由审查者完成。扫描件需先提取并检查原页。定期更新来源时，请保留版本和原始摘录位置。
