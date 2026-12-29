# 定位和裁决接口

Python 3.10+ 标准库。在 Skill 目录运行下例，输出须为新路径。

```sh
python review.py sample.json example-review.json
```

sample.json 是自编语句。预期 direct_limitation，且 partial 为真。给定语句明确择优，不能反推离散度。原任务另有输出字段时，将判断映射回工单，保留工单原名。

## 准备一篇文章的一条目标主张

- document 包含 id、version、source 和 units。units 把唯一位置映射到可引用文本，位置例为“物理页 4 / 表 2 / 方法 A / 测试均值”。尽可能保留完整段落和表头，另存原始文件哈希。原文只读，按授权使用。多篇按文献及版本分别运行。
- claim 写清要使用的主张与限定。checks 是有序数组，每项含唯一字符串 id、dimension、question、critical 布尔值。先冻结关键项，省略 critical 时按关键项处理。
- votes 列出每个检查点每名审阅者的一次判断。check 关联 id，reviewer 写真实角色或注明示例，why 给理由，status 使用 SKILL.md 中的五类。unknown 增加 need。anchors 中每条含 doc、version、locator、quote。用同一文献的多个位置时逐个列明，跨文献另开表。未填的检查点留作 unknown。
- 有实际分歧才使用 decisions 数组。每项给 check、by、reason、select，select 指向一个现存 reviewer。原始意见会保留。若发现新证据，另存新版本输入重跑，记录新增位置。脚本无法核实审阅者身份和独立性。

## 输出与边界

rows 保留原评及定位问题。定位检查采用 NFC 和空白归一，返回归一文本的零起点半开区间及 SHA-256。原始坐标须回到原文件核对。歧义、错版、缺理由或证据不足会使该项暂缓，必要时缩小位置或增加上下文再跑。短数字只能作字面检查，不能代替符号、脚注和统计定义核对。缺少源材料时切勿把推断写进 units。证据库从外部提供，文件被替换后要重新抽取再评。

overall 结论见 grade。有效关键项有 observed 得 direct_limitation，否则有 unknown 或无适用项得 undetermined，存在 possible 得 conditional，其余 supported_within_scope。partial 独立反映未知或无适用关键项。needs_review 列出存在风险、未知或定位未通过的项。只比较相同口径的结果，变更时查看 protocol_sha256、document_sha256 和 input_sha256。文献身份、版本、检索范围及量表语义仍需人工核对。不可将同源摘要与表格当作两次独立验证。

