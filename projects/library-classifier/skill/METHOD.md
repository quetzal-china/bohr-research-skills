# 字段与恢复

元数据为 UTF-8 JSON，以输入内的相对 POSIX 路径为键。示例由公开书目元数据构造。文件是演示用登记卡片。

```json
{
  "intake/preprint.txt": {
    "title": "Attention Is All You Need",
    "first_author": "Vaswani",
    "year": 2017,
    "kind": "preprint",
    "arxiv": "1706.03762v1",
    "project": "transformers",
    "tags": ["attention"],
    "evidence": {
      "title": "https://arxiv.org/abs/1706.03762v1#Title",
      "first_author": "https://arxiv.org/abs/1706.03762v1#Authors",
      "year": "https://arxiv.org/abs/1706.03762v1#Submission history",
      "kind": "https://arxiv.org/abs/1706.03762v1#Cite as",
      "arxiv": "https://arxiv.org/abs/1706.03762v1#Cite as",
      "project": "演示项目工作单#项目",
      "tags": "https://arxiv.org/abs/1706.03762v1#Abstract"
    }
  }
}
```

同组字段还有 authors（文本数组）、venue、doi、version、relation_to（输入相对路径）及 preferred（布尔值）。受支持的 kind 值为 paper、preprint、conference、thesis、supplement、revision、data、code、metadata、notes、scan、other。没有线索的文件落到 unclassified。脚本只验证来源定位已填写，需要运行者对照实物判定。DOI、arXiv 两类标识分别规范化；标题作者年碰撞仅列为候选关系，即使候选只有两份也不能代表同一成果。

```text
source/intake/preprint.txt
output/library/transformers/preprint/2017/Vaswani - 2017 - Attention Is All You Need.txt
output/library-index.json
output/library-index.csv
output/operations.jsonl
```

CSV 用于筛选路径、状态、类型、标题、DOI、标签。JSON 保留每字段出处、权限位、哈希、分类、归档关系、错误与未确认信息。首次 apply 得到 copied；相同输入重跑得到 already_present。未知字段和 PDF 探查局限留在图书索引里，任务级是否完成由原要求决定。软件不会自动探测 OS ACL、扫描 OCR 或解析版本语义。

恢复前保留索引和日志，且只在授权的独占输出目录执行。

    python path/to/scripts/organize.py rollback --output OUT

恢复检查每条实际创建记录对应的文件哈希，改过的副本保留并写进 recovery.json。恢复后原输入可立即重新生成目录；library-index.json 和 CSV 是上次整理的快照，执行下一次 plan 更新。进程突然退出时，未写入日志的文件应人工根据输入哈希与目标路径核对，重跑可补齐其余文件。平台上用同一环境复跑；其他文件系统如不支持硬链接会记录失败，源内容保留。
