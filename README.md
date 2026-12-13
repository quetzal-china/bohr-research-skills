# 科研工作流 Skills

[打开科研工作台](https://quetzal-china.github.io/bohr-research-skills/)可直接查看清洗证据、比较数值误差与容差，或打开演示稿预览。两个交互工具都在浏览器本地读取所选 JSON，也可下载单文件离线使用。

[系统综述证据浏览器](https://quetzal-china.github.io/bohr-research-skills/projects/systematic-review/examples/flow.html)可以按筛选阶段展开记录，逐条回查论文来源及未取得全文的项目，或导入自己的综述结果。

每个作品在自己的目录中提供使用说明、可复现的示例、测试和可独立使用的 Skill。示例使用的材料和验证范围见各项目 README。

## 看一份实际结果

- **跨库重复出现的论文如何筛选？** [三源检索到系统综述](examples/literature-screening/)把 4 条题录归并为 2 份待审报告，每条来源都能回查。

- **一个空白读数代表什么？** 下载[离线证据浏览器](projects/data-cleaning/examples/evidence.html)到本地打开，选择一行即可回看原始读数、换算因子和检出限。也可以导入自己用清洗工具导出的台账与测量表。
- **排版迁移后图表还可编辑吗？** [四页演示稿预览](projects/slide-adapter/assets/preview.png)和[双渲染器验收记录](projects/slide-adapter/DEMO_VALIDATION.md)展示同一算例在 PowerPoint 和 LibreOffice 中的结果。
- **代码跑通、R² 一致，回归系数就对了吗？** [NIST Longley 复现实验](projects/method-reproduction/README.md)逐项列出七个系数和容差，可用下载的认证数据复算。
- **候选选题与哪些研究已经重合？** [材料研究的近邻比较报告](projects/research-novelty/examples/materials-assessment.md)列出直接先例、部分重合项和未取得全文的证据缺口。

## 作品

<!-- projects -->

| 项目及使用说明 | 可复核的产物 | 官方赛题 |
|---|---|---|
| [引文与事实核验](projects/citation-audit/README.md) | 把稿件原句与来源摘录定位到可重查的文本位置，标出部分支持和待补证项。 | [题面](https://play.bohrium.com/challenge/challenge-cbe96f01) |
| [科研数据清洗](projects/data-cleaning/README.md) | 按字段字典换算单位，区分零值与检出限；用行级台账对账。 | [题面](https://play.bohrium.com/challenge/challenge-a0e888fa) |
| [可追溯科研图表](projects/evidence-plots/README.md) | 把图中的样本数、汇总量与不确定性连回原始数据。 | [题面](https://play.bohrium.com/challenge/challenge-9562cc8d) |
| [多库联合文献检索](projects/federated-search/README.md) | 跨库收集小页元数据，再离线回放并追溯合并及未读取的结果。 | [题面](https://play.bohrium.com/challenge/challenge-5c918ff0) |
| [论文公式核读](projects/formula-reading/README.md) | 从 MathML 保留公式结构，对有来源的代入值检查量纲和定义域。 | [题面](https://play.bohrium.com/challenge/challenge-7c37626c) |
| [文献与资料分类](projects/library-classifier/README.md) | 按来源信息整理文件，通过哈希核实复用和恢复。 | [题面](https://play.bohrium.com/challenge/challenge-666fefb0) |
| [LaTeX 写作与编译](projects/latex-build/README.md) | 编译并检查交叉引用、公式与可阅读的 PDF。 | [题面](https://play.bohrium.com/challenge/product-arena-07-865de7e4) |
| [论文方法复现与核验](projects/method-reproduction/README.md) | 将实际计算结果与有来源的参考量和容差逐项核对。 | [题面](https://play.bohrium.com/challenge/challenge-da62e8d4) |
| [研究设计与统计审查](projects/methods-review/README.md) | 按实验单位复核重复测量与配对证据。 | [题面](https://play.bohrium.com/challenge/challenge-9e7302fd) |
| [实验参数的约束与敏感性](projects/parameter-advisor/README.md) | 在有来源的有限参数范围中核对预算、误差和候选方案。 | [题面](https://play.bohrium.com/challenge/challenge-ec02b694) |
| [科研选题与创新性核查](projects/research-novelty/README.md) | 将备选课题与近邻工作比较，区分已覆盖问题和仍需验证的假设。 | [题面](https://play.bohrium.com/challenge/challenge-041f89c5) |
| [学术演示文稿模板适配](projects/slide-adapter/README.md) | 迁移可编辑的演示内容，检查目标母版、版式和导出预览。 | [题面](https://play.bohrium.com/challenge/ppt-710fbc72) |
| [系统性文献综述](projects/systematic-review/README.md) | 区分文献记录、报告与研究，复核筛选计数、纳排理由和证据表。 | [题面](https://play.bohrium.com/challenge/challenge-51977f9b) |
| [批注与版本核对](projects/reading-annotations/README.md) | 回查同一论文的首页摘要和第八页，区分换版和同版内部数值冲突。 | [题面](https://play.bohrium.com/challenge/challenge-c050aaed) |
| [实验异常与重复测量](projects/experiment-anomaly/README.md) | 用 NIST 载荷传感器数据辨别最大读数与最大重复测量差异。 | [题面](https://play.bohrium.com/challenge/challenge-8354c69a) |
| [检索覆盖与遗漏分析](projects/search-coverage/README.md) | 用独立参考集对照两轮补检，单列已返回但身份有争议的文献。 | [题面](https://play.bohrium.com/challenge/challenge-0467f5db) |
| [论文论证审查](projects/argument-review/README.md) | 对照两个公开版本的摘要，逐处检验引文归属。 | [题面](https://play.bohrium.com/challenge/challenge-16d4414d) |
