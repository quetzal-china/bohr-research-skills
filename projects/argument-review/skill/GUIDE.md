# 引文回查工具 1.0

Python 3.10+ 标准库，离线运行。Agent 可直接使用 SKILL.md，无需先把论文改成专门格式。脚本适合多版本、长稿、跨章节引文的复核。允许自己的审查字段，输出保留原有审查内容。不要把工具输出直接当作平台 result.json。

## 最小示例（自编，非正式案例）

新建 UTF-8 文本 paper.txt，内容如下。

```text
方法：调查一个城市的通勤者，没有干预。
结果：骑行者报告的通勤时间较短。
讨论：骑行能缩短所有城市居民的通勤时间。
```

同目录建立 plan.json。

```json
{
  "case_id": "example",
  "scope": "三行节选",
  "sources": {"m": {"file": "paper.txt", "origin": "自编示例，第一版"}},
  "checks": [{
    "id": "C1", "status": "issue", "kind": "证据不足",
    "severity": "高，直接影响主结论",
    "anchors": [
      {"role": "claim", "source": "m", "quote": "骑行能缩短所有城市居民的通勤时间。"},
      {"role": "design", "source": "m", "quote": "调查一个城市的通勤者，没有干预。"},
      {"role": "result", "source": "m", "quote": "骑行者报告的通勤时间较短。"}
    ],
    "basis": "距离较短也可能影响交通方式选择。单市调查未区分这一解释，无法支持跨城市因果推广。",
    "revision": "在受调查的这个城市，骑行者报告的通勤时间较短。"
  }]
}
```

从 Skill 根目录运行 `python scripts/anchor.py plan.json located.json`。平台中可将脚本路径换成 /skills/weekly-skill/scripts/anchor.py。示意输出节选如下。

```json
{"id":"C1","status":"issue","all_located":true,"anchors":[{"role":"claim","state":"located","lines":[3,3]}]}
```

## 如何使用结果

- sources 的文件名相对 plan.json。每个版本单独命名，可给上次回查输出的 sha256 固定文本字节。origin 写论文版本与原页码映射。保留原 PDF 供视觉核对。文件不可读、无法提取或哈希改变单独标明。
- 检查项 ID 唯一。status 用 pass、issue、pending、unchecked。逐条附真实摘录，空白换行可变化，数值、符号和大小写按原文。不要输入省略号代替原句。遇重复可扩长摘录或给锚点加起始行 line（从 1 计）。
- chars 是解码后字符的零起点左闭右开区间，lines 是从 1 开始的 LF 起止行。segment 按换页符分段，仅在提取流程保留真实页界时才可映射到 PDF 页码。before、after 供重读上下文，不能取代原页。
- 多处命中会列前两处。无法唯一定位时保留 proposed 并把确定判断暂列 pending。待查清单 needs_review 包括未检查项。程序不推断论证真假、作者立场、表格跨列含义或来源完整度。抽取时丢失的上下标需人工核定。
- 每次写入新路径以保留历史。如果格式错误，按错误提示修复输入重跑。扫描件不直接交给脚本。无文本层时记录缺口、请求原件或人工转录并核实。
- 数值请连同正负号、完整数位、单位和组名引用。短引句若紧邻分开的符号或千位分隔符，优先扩展到完整句子再查。工具无法恢复所有排版丢失的含义，尤其是表格、上下标和跨列数字。
