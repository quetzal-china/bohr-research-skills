# 科研数据清洗与处理

[直接打开证据浏览器](https://quetzal-china.github.io/bohr-research-skills/projects/data-cleaning/examples/evidence.html)，选一条低于检出限的记录，再与实际测得的零比较。也可从本机导入清洗台账与测量表。

将仪器或科研记录的分隔文本表按数据字典清洗，每一条保留、去重和待核验记录都能追溯至原始单元格。适用于已有明确观测主键、单位字典和缺失标记的表格。

## 一分钟浏览清洗证据

1. 下载 [evidence.html](examples/evidence.html)，用浏览器直接打开文件。默认显示工具实跑的合成河流监测示例。切换到来源行 4 核对 `<50 µg/L → <0.05 mg/L`，来源行 5 查看实测零。GitHub 中可用 **Download raw file** 下载后打开。
2. 在项目根目录运行 `python -B examples/demo.py --out demo-output`，选中生成的 `ledger.jsonl` 和 `measurements.csv`，点击 **打开本地文件**。自己的数据同样选择 `clean.py` 同次运行输出的这两份文件。
3. 在 **选择来源记录** 切换观测，查看原值、处置、限值与单位因子。选择来源行 3 可追到同义重复保留的来源行 2，来源行 11 显示未检出类型。文件在浏览器本地读取。

维护示例时运行 `python -B examples/demo.py --embed-evidence`，将工具生成的两份示例输出嵌入页面。

## 命令行

```sh
python -B examples/demo.py --out demo-output
python -B skill/clean.py input.csv rules.json fresh-output-dir
python -B -m pytest -q -p no:cacheprovider
python -B tools/pack_check.py
```

运行只需 Python 3.9+ 标准库，测试另需 pytest。输入编码默认 UTF-8（接受 BOM），可在规则配置中指定其他已知编码和分隔符。输出目录使用新路径。

| 文件 | 内容 |
| --- | --- |
| `clean.csv` | 规则处理后可用于下游分析的值，保留各列和行顺序 |
| `measurements.csv` | 逐条保留记录、逐数值字段提供观测类型、观测值或删失符号与限值、目标单位和质量标记 |
| `ledger.jsonl` | 每条原始记录、转换值、原字段状态、单位证据、处置结果与引用行 |
| `quality.json` | 与行级台账同源的清洗计数和输入、规则哈希 |

从 [示例规则](skill/example-rules.json) 修改字段、主键和转换字典。目标范围以目标单位定义。空白、未测、未检出、漏录和低于检出限在台账里有独立状态。真值 0 保留为 0。相同主键且转换后的内容与测量状态都一致时保留首行。不同内容的同键记录和单位未知行保留在台账供核验。

读取测量时以 `(clean_row, field)` 为键。 `clean_row` 是从 1 开始的 `clean.csv` 数据记录序号，按 CSV 记录数计，遇到有引号的多行值也只算一条。 `source_line_end` 对应台账中的原始 CSV 记录终止行。 `measured` 才有 `value`，其中可以是 0。 `censored` 有独立的 `operator`、`limit`，支持上限和下限。缺失状态留空这两类数值。 `unit` 来自规则声明，未声明时为空。只对实测值求均值时先筛选 `observation_type == "measured"`，同时报告剔除的缺失和删失数。

演示输入为合成河流数据。仅按原始整行去重会保留全部 10 行，规则清洗得到 6 条可分析记录、1 条同义重复、2 条键冲突及 1 条未知单位。演示同时核对数值零、检出限和范围外记录。该对照衡量原始字符串去重的局限，平台固定案例及基础 Agent 表现需要官方评测。

辅助程序支持单表与乘法单位换算。带偏移的单位、广义时间解析、多表连接、指定插补等由案例运行 Agent 按题面编写适配并保留来源定位。目录里的 `skill/` 是玻尔任务 `challenge-a0e888fa` 的文本材料，GitHub 公开链接的可访问性以发布后回读为准。
