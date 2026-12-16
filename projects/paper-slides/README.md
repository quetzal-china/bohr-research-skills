# 论文转学术 PPT

[离线查看两处 84.9](examples/inspect.html)（保存到本地后打开） · [Agent 工作流程](skill/SKILL.md) · [输入与命令](skill/METHOD.md)

研究者把一张大表拆成几页报告时，容易把同值单元格的出处写反。BERT 表 5 的 **84.9** 同时对应两个实验条件。No NSP 模型在 QNLI 上取得 84.9% 的准确率。在另一行，左到右模型加 BiLSTM 后的 SQuAD F1 也是 84.9。两处数值一样，对应的比较方向和单位却不同。

## 跟着原表做一次三分钟报告

[Devlin 等，BERT 第一版，第 11 页](https://arxiv.org/pdf/1810.04805v1#page=11)和[第二版，第 8 页](https://arxiv.org/pdf/1810.04805v2#page=8)都能找到开发集消融表。20 个结果单元逐项一致，物理页码不同。示例采用第二版，计划 5 页、180 秒。时间为讲稿分配，未测量实际讲述时长。

| 页 | 听众需要回答的问题 | 决定性证据 |
|---|---|---|
| 1 | 哪种预训练选择影响了结果？ | 第 5.1 节和表 5，限定 BERT base 架构及开发集 |
| 2 | 哪些条件保持一致？ | 同一预训练数据、微调方式与超参数，第一组对照去掉下一句预测 |
| 3 | 去掉下一句预测后怎样？ | QNLI 准确率从 88.4% 降至 84.9%，SQuAD F1 从 88.5 降至 87.9 |
| 4 | 左到右模型微调时加入 BiLSTM 后怎样？ | SQuAD F1 从 77.8 升至 84.9，QNLI 准确率从 84.3% 降至 84.1% |
| 5 | 还差多少？ | SQuAD F1 相较双向 No NSP 仍低 3.0 分，无法据此单独归因于上下文方向 |

## 先复算，再检查错位

Python 3.10+，核心只依赖标准库。无参数示例离线核查页计划，输出主张及受控错位结果。单测另需 pytest。

```sh
python examples/demo.py
python examples/controls.py
python tools/pack_check.py
python -m pytest -v
```

在同一张表中，依次把每个单元的来源换成其他 19 个单元之一，保留目标页行列。380 个受控替换中，逐值比较发现 376 个。剩余 4 个错位来自两对重复数值 82.1 和 84.9。结合条件与指标检查，380 个全部拒绝。这个结果衡量对已标注坐标的检查能力。错误的原文摘录、错误标注和自然语言推断仍需读者核实。

若要直接从原 PDF 复核，把上面两个 PDF 分别保存为 papers/v1.pdf 和 papers/v2.pdf。安装 Poppler 的 pdftotext，运行 `python examples/originals.py papers`。脚本按原始文件哈希确认版本，再查表题、表头、四行标签与五个任务数值。源文件改变时需重新核实，不能沿用旧页码。

## 生成可编辑源稿

设计稿和论文原件不随仓库分发。可参照[测试模板生成说明](examples/TEMPLATE.md)在具备相应工具的本地环境重建空白模板，也可在自己的模板副本上准备五页。每页都要有原生讲者备注和有初始文字的文本框。按以下角色命名，或编辑 [outline.json](examples/outline.json) 的 slots 以适配实际名称和占位符索引。

| 页 | 文本框 | 另需原生表 |
|---|---|---|
| 1 | Title、Subtitle、Source | 无 |
| 2、5 | Title、Subtitle、Reading、Caveat、Source | 无 |
| 3、4 | Title、Subtitle、Caveat、Source | 3 行 3 列，含列头，所有格有占位字，不合并 |

```sh
python skill/bind.py inspect seminar.pptx
python examples/demo.py --template seminar.pptx --out run
python skill/bind.py verify seminar.pptx run/facts.json examples/outline.json run/talk.pptx verified.json
```

使用新目录。run/talk.pptx 是可编辑稿，run/evidence.json 含每页出处、算式、时间和复核提示。讲者备注中的 Sources 保留引用，原生表可逐格编辑。若模板仅有母版或页数不一致，先在工作副本中安排实际页面。绑定程序只改指定文本和备注，不生成缺失版式；外部图片、裁剪、数学排版、原模板的混排样式与多层项目符号仍需单独核查。

## 渲染复验

安装 Poppler。用目标软件导出 run/talk.pdf 后运行下列命令。省略 --pdf 时会尝试隔离配置的 LibreOffice Impress，需要安装 Impress 组件。

```sh
python skill/render.py run/evidence.json run/talk.pptx review --pdf run/talk.pdf
```

本地演示使用 PowerPoint 实际导出，源稿 5 页、两张原生表、5 页原生备注。模板 28 个母版、版式、主题及关联部件逐项哈希相同。PDF 的 39 个预期字段或表格位置按页检索均命中，数字重复次数核对通过，并逐页目视检查。页内字符串回查无法辨识所有表格排列错误，仍需检查原生坐标、图像与实渲。实际模板、字体和软件版本改变后应重新检查。

