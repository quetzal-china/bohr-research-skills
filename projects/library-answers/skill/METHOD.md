# 引文回查工具

Python 3.10+，从本目录执行。纯文本、CSV、TSV、DOCX 主体仅用标准库。直接读 PDF 文本块可选 PyMuPDF，实测版本 2.2。环境允许时可用 `python -m pip install pymupdf==2.2`。没有 PDF 依赖时其他格式仍可用。

## 最小示例

创建独立临时目录，放一份自编小样。示例文件夹 docs 必须是新目录。以下命令在 Skill 目录的 POSIX shell 中运行，也可自行保存对应的 UTF-8 文件。

```sh
mkdir docs
printf 'Reading 17 ms\n' > docs/a.txt
python cite.py docs order-example.json report.json
python cite.py docs order-example.json report.json --verify
```

预期输出一条可定位主张，位置 p1.l1，从字符 0 开始。正式工单要换成自己的授权清单、问题与引用。不要把示例目录当成待查资料。

## 数据与输出

- 根路径和工单为两个独立输入。files 是相对路径到元数据的映射，只打开 read 为 JSON 布尔真且在清单中的普通文件。路径用 /，不跟随符号链接。先自行按权限盘点完整目录，脚本不推断授权或发现清单外文件。先处理目录父级权限和硬链接，不能用副本绕过原限制。
- edition 为出版物版次，revision 为行政修订号，source 为出处，metadata 可放作者、标识、年份、授权记录位置等。它们来自调用者，需先查原始记录。sha256 可填可信旧哈希，变化时该路径停止出证。相同字节的不同版次声明标为 edition_conflict，先查清再采用。
- questions 含唯一 id、question 和 terms 词组数组。scope 可列出本题允许的路径子集，默认检查清单内所有可读材料。hits 按命中词数返回原文候选与位置。检索使用 NFKC、大小写折叠和连续空白合并，按子串召回。候选排名无法证明相关性或查全率。
- claims 可省略。每条包含题内唯一 id、statement 和 refs。每个 ref 给 path、quote，可补 edition、revision、sha256、at、offset 和需要在引文中照录的 value 和增益 gain。两项如提供，必须在同一 quote 内出现。measurement.key 保留 work、edition、metric、split、baseline、字节哈希、位置和偏移。work、metric、split、baseline 都是调用者按原文填写的标签，未知为 null。它们的含义需人工核实。matched_editions 列出检索命中的版次，跨版时逐版回答。所有引用在本题范围内且逐一唯一定位后，才返回 linked 和候选句。检查不涉及语义、换算、因果关系或结论真伪。冲突写在 conflict，缺失项列入 missing。展示前由审查者核实句子、表头、方向、否定和权限。
- 引文经 NFC 和空白统一后逐字匹配，offset 从 0 起算。文本按换页符及物理行编号，位置形如 p2.l3。CSV 用逻辑行列 r2.c3。DOCX 的 body.para5 是主文档 XML 第五个段落，包含表中段落，不含脚注、页眉、批注与文本框布局。PDF p1.b6 为物理页 1、文本块编号 6，从 1 起算。PDF 需核对原页视觉顺序、换行断词与跨栏片段；工具不做 OCR、数值单位推断或跨段拼接。
- 失败路径有原因，部分页无文本时标明页号。单文件最大 50 MB，DOCX 主体 XML 最大 30 MB。适用于受信任的小型科研库。批量处理按授权子目录拆批，再合并清单和去重。空引用、越权、过期、重复命中或缺失引用不进入已定位主张。只得到候选、材料不足或有受限文件时保留 incomplete。局部可回答的题仍可使用。
- 复查复用原工单、根目录与解析器版本。--verify 重新读取并与已有报告完整比较，有变化返回非零。恢复时从保留的源文件和工单重建另一份报告，再核对哈希和引文。脚本不修改源库，不复原已丢失的原文。输出应写在源库之外的新路径。报告含授权内的引用和工单标识，按受众另行脱敏。

