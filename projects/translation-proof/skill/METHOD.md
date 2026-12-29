# 校稿接口

Python 3.10+，从本目录执行。输入为 UTF-8 JSON。无网络调用或模型依赖。自编的两句示例刻意留下一处语气变化和一句缺译。

```sh
python align.py input.json draft.json trial
```

预期 total 2，missing 包含 P2，review 包含 P1 和 P2。P1 的 could 使“薄层厚度可能小于 5 μm [2]”更合适。P2 可译为“限值条件为 x < 5。”将译文写进 trial/resume.json 的相应 zh 后执行下行。

```sh
python align.py input.json trial/resume.json trial2
```

### 输入

- 原文文件的 document 标明作品和来源，revision 可选。segments 按阅读顺序列稳定 id、locator 与 source。每句、题注或表格单元各占一项。不可读项也给定位，source 留空。对需原样出现的公式、引文格式或测量对可给 fixed 字符串数组，均须在本句有依据。题面允许的等价换算另给译注。
- 可选 terms 的每项含 en、允许的一组 zh。可选 ids 限定适用段落，case_sensitive 可区分缩写。术语提示检查局部出现，不能检查所有词义和重复次数。
- 译文数组以 id 对齐，zh 为翻译，note 为译法依据，uncertain 留下疑问。先输出空稿可用空数组。原文和草稿内部均不得有重复 id。程序不猜缺失段落的编号。
- 选用 JATS XML 时，可对可信本地 JATS 用 load_jats(path) 读树，再将已核对的段落 Element 交给 jats_text(element)，sup 和 sub 分别转成 ^{…} 和 _{…}。MathML、图像与复杂公式保留 inspect 提示，需看原件。不要把全文直接当一个段落。处理 PDF 时可把获准文本层对应的 page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"] 交给 raised_digits。它按相邻数字跨度的字号与基线推测上下标，返回文本和位移列表。只针对水平排版的独立小字号数字；旋转、混排、整行上浮、脚注与公式仍看渲染原页。该可选步骤另需 PyMuPDF，公开示例实测 2.2。

### 输出及复核

新输出目录内有 parallel.html 双语译稿、review.json 和按原顺序的 resume.json。后者可编辑，携带原句与位置哈希。换版或定位变动时出现 source_changed 或 origin_changed，未处理的哈希会继续保留。若原文有删段，先从原译稿另存 unknown_ids 对应的记录。核定后用当前原句重译，仅对复核好的条目替换为 review.json 对应的新哈希。始终用新目录重跑，旧稿不覆盖。

number_unit、citation、script 分别查局部数字及常见单位、方括号数字文献、已标注的上下标。bound_review 查数值邻接的符号；literal 对照固定片段；term 检查术语表；scope_review 与 polarity_review 提醒核对英文语气和汉语否定。均允许有依据的异译，数值换算、非标准单位、括号形式、长句内重排或词义替换需回读。no_automatic_alert 表示没触发已配置的提示。程序无法判断用户是否遗漏源句、校对摘要之外的支撑、或验证同一句里的两个对象有没有互换。原材料无法读取时按工单列明原因和可接管位置。
