# 学术 PPT 模板适配

[直接查看四页导出预览](https://quetzal-china.github.io/bohr-research-skills/projects/slide-adapter/assets/preview.png)。第三页的柱图来自可编辑数据工作簿，两种渲染器的字体与柱色差异见[验收记录](DEMO_VALIDATION.md)。

把已有研究材料或演示稿里的主张映射到真实 PowerPoint 模板的占位符，交付可编辑 PPTX、实际 PDF 和可复核的页级来源。

![复合梯形公式四页示例的 PowerPoint 导出预览](assets/preview.png)

支持学术页面重建、引用原图和把有明确来源的两列 CSV 画为原生 PowerPoint 柱状图。适配器验证目标母版、版式和主题部件，检查保存后的真实版式关联，回读 PDF 页数、可见文本、图像数及字体名。呈现质量、语义、图示与原始证据的一致性仍需逐页检查。

## 本地示例

安装 Python 3.10+。PDF 后端可用 PATH 中的 LibreOffice 或 Windows 桌面 PowerPoint。

```text
python -m pip install -r skill/requirements.txt pytest
python tools/demo.py
python -m pytest -q -p no:cacheprovider
python tools/pack_check.py
```

示例实际计算复合梯形公式的误差，将原稿中的定量结论保留到新稿。输出见 `demo-output/rendered/`，含 `presentation.pptx`、`presentation.pdf`、`result.json`、`slide-plan.json` 和 `change-log.json`。输入及默认对照模板在 `demo-output/inputs/`。

Windows PowerPoint 与 Debian 容器内的 LibreOffice Impress 26.8.3.1 均实际生成四页 PPTX 与 PDF。两种渲染均保留 13 个可见文本和图表标签，源稿定量结论可回读。字体回退、换行及柱色可能因软件而异。 [示例验收记录](DEMO_VALIDATION.md)

## 使用实际模板

```text
python skill/slide_adapter.py inspect path/to/target-template.pptx
python skill/slide_adapter.py doctor
python skill/slide_adapter.py build path/to/case.json path/to/plan.json path/to/output --work-dir path/to/work
```

`skill/plan-example.json` 说明计划的最小字段。使用检查命令返回的版式键和占位符编号，根据实际汇报要求编排页级主张与来源。来源文件路径相对于 `case.json`。PDF 和 PPTX 使用从 1 开始的页码。工作单需要迁移已有稿件时，填写起始演示文稿和逐条保留记录，逐页检查内容重组。

`make-example` 会在指定目录生成一套小型可运行输入，包括目标模板、计划和一条带来源的论述。暂存目录可显式指定，生成器支持工作与输出位于不同磁盘。无法导出或核查 PDF 时，`--allow-pptx-only` 可在独立输出目录保存已验证的可编辑 PPTX 与部分完成记录。

自动构建覆盖布局迁移。带动态效果、自定义图表或必须在原稿上逐个保留形状的任务，需要使用具备相应功能的编辑器并单独复核。

赛题提交目录为 `skill/`。演示产物随本地运行生成。公开作品 URL 采用总控约定的发布路径，仍需实际发布后核查。
