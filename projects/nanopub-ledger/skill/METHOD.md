# 离线四图接口

适用于从表格中已经定位的单一测量值，尤其是不同物理量同值、跨版重算和数值带不对称误差的情况。只需 Python 3.10+ 标准库。不联网，不创建账户，不签名或注册持久标识。

## 最小复跑

在 Skill 目录读 sample.txt 与 sample.json。二者是自制示意材料，时间和署名仅供演示。运行以下命令。

```sh
python emit.py sample.json trial
```

预期终端输出 `ok 1 records 0 review`。trial/index.json 含一项，指向一份 .nq 文件。示意读数 12.5，误差负向 0.2、正向 0.3，单位 mm。每次使用新目录。对经过其他人或独立提取流程核过的台账，可调用 `python emit.py packet.json new-run --reference reviewed.json`。参考与输入使用同一结构。只比较实际提交的行，不检测整个材料的遗漏。用独立清单核对覆盖率。

## 输入

输入 UTF-8 JSON，根对象含可选 case_id 和两个数组。

- sources 中每个对象包含唯一 key、题名 title、作者字符串数组 authors、四位年份字符串 year、版本 version、实际输入文件字节的 SHA-256 小写十六进制 sha256。可选提供可公开的 HTTPS 原文 url 和作者元数据链接 byline。只提供已核实元数据。不要在链接中放访问凭据。
- cells 中每个对象包含来源键 source、能唯一定位一项测量的 locator、主体 subject、物理量代码 relation（字母数字及 _ . : -）、单位 unit、适用范围 scope、取自原单元格的 raw、核验理由 basis、十进制字符串 value。若有误差，minus 与 plus 为非负幅度字符串，本身不含方向。置信水平、误差类型、对照、子组或限定语应写入 scope，不从误差数字推断它们。原文没有说明时明确写未知。复合单元格须给每个子读数独立定位。
- raw 支持单值、v±e、v+上−下和“数值 负向幅度 正向幅度”三列。三列先检查原表头顺序。若原始列不满足顺序、上下界为绝对区间、存在科学计数法或复杂修饰，保留原证据并由 Agent 按任务格式直接交付。不要擅自换算。方向相反、属性错置或错误引用需要回到原表复核。

## 输出与失败处理

index.json 的 records 保存来源、原值、断言 ID、文件名与文件字节哈希。cell_indices 从零开始。状态 ok 表示有有效记录且无复核项，partial 表示存在待核项，empty 表示没有可输出单元。review 列出理由和索引，可从输入原行恢复。同一文件哈希、版次、定位仅合并完全相同单元，有冲突的组单独列出。参考核验按来源键和坐标精确回放，包括文字差异。此严格模式只应用于同一版台账，不能据此裁决跨版科学分歧。坏 JSON、损坏的参考台账、路径冲突或写入失败时先核对输入与已写文件，再换新目录复跑。

## RDF 约定

每份 UTF-8 N-Quads 文件只含一项断言。采用 [Nanopublication 指南](https://nanopub.net/guidelines/working_draft/)的结构，用本地 UUID URN 区分记录与四个图。

| 图 | 关键关系 |
|---|---|
| Head | 记录类型 np:Nanopublication，以及 np:hasAssertion、np:hasProvenance、np:hasPublicationInfo 三条链接 |
| Assertion | 限定于该文件的主体 → reports/量代码 → 单一测量节点。附数值、单位、条件和可选误差 |
| Provenance | 断言图经 prov:wasDerivedFrom 连到来源节点，保留坐标、原片段、核验理由、作者顺序、题名、年份、版次和文件哈希 |
| PublicationInfo | 记录连到本次导出软件，标记为本地草稿 |

np 命名空间为 http://www.nanopub.org/nschema# 。本地术语使用 https://example.org/measurement-ledger/v1/ ，仅供本示例区分字段，不宣称外部本体等价。标识由排序后的原始字段确定，任何原字段变化均可能改变 ID。未做跨文献实体同一化。普通叙述关系导出可沿用相同四图结构，在断言图表达原始关系，保留极性、模态、条件和间接证据，在溯源图逐条列明片段位置。没有可信来源的猜测应进入待核清单。

N-Quads 文件可用标准 RDF 数据集解析器独立读取。解析成功只验证序列化和结构。脚本不读取 PDF，不替用户判定语义蕴含、真值、最新版本或证据独立性。
