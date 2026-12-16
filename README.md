# 科研工作流 Skills

本分支收录 39 个独立项目。下方作品表中的“离线页”可下载后用浏览器打开。每个示例都说明数据范围和仍需核对的判断。早期线上工作台仅展示其中一部分。

## 从一个问题开始

- **改变分母，结论会反过来吗？** [论文篇数与占比](projects/trend-audit/README.md)比较会议扩容和缩写的影响。[配方与龄期](projects/analysis-pipeline/README.md)比较按行计算和按共同配方计算的强度差。
- **相同的数字，能作同一种解释吗？** [跨版本问答](projects/library-answers/README.md)把准确率绑定到出处。[来源表到幻灯片](projects/paper-slides/README.md)保留行列位置。[从测量到断言](projects/nanopub-ledger/README.md)用量纲区分相同数值。
- **应该先读哪几篇？** [筛选队列](projects/screening-priorities/README.md)按阅读预算回放。若来源发生变化，可以[检查新增文献](projects/literature-watch/README.md)，再[查看哪些结论受影响](projects/research-inquiry/README.md)。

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
| [文献筛选与排序](projects/screening-priorities/README.md) [离线页](projects/screening-priorities/examples/budget.html) | 按会议年调整阅读预算，回查 479 条记录的候选顺序和漏项。 | [题面](https://play.bohrium.com/challenge/challenge-2dd1f64c) |
| [增量文献追踪](projects/literature-watch/README.md) | 复盘 11 条版本记录和五个采样点，分开旧文重新索引与真正的新发现。 | [题面](https://play.bohrium.com/challenge/challenge-1e85736f) |
| [研究质量评估](projects/quality-evidence/README.md) [离线页](projects/quality-evidence/examples/recheck.html) | 查清峰值和多次平均值分别回答什么问题，检查方法和训练预算的证据。 | [题面](https://play.bohrium.com/challenge/challenge-bace1c46) |
| [专利与技术文献检索](projects/patent-trail/README.md) | 在同一类文具上分开申请、授权、更正作用范围和待确认事项。 | [题面](https://play.bohrium.com/challenge/challenge-ad3e9357) |
| [科研文档解析](projects/document-structure/README.md) [离线页](projects/document-structure/examples/order.html) | 比较不同解析路径的分栏阅读顺序，检查图中文字对排序的影响。 | [题面](https://play.bohrium.com/challenge/product-arena-08-3027d350) |
| [科研图表解析](projects/figure-evidence/README.md) [离线页](projects/figure-evidence/examples/explore.html) | 从 NOAA 图像恢复两组观测，对照原表定位缺口和精度限制。 | [题面](https://play.bohrium.com/challenge/challenge-f35e4ca5) |
| [科研文献翻译](projects/translation-proof/README.md) [离线页](projects/translation-proof/examples/proof.html) | 复核上下标、否定范围、术语和版本，浏览改动与合法异译。 | [题面](https://play.bohrium.com/challenge/product-arena-01-5a9928c1) |
| [多文档比较与整合](projects/paper-matrix/README.md) [离线页](projects/paper-matrix/examples/inspect.html) | 从五篇论文逐格回看指标、单位和实验条件，隔离表文矛盾。 | [题面](https://play.bohrium.com/challenge/challenge-95061011) |
| [文献数据标准化](projects/literature-normalize/README.md) [离线页](projects/literature-normalize/examples/inspect.html) | 同一个天文事件的相同中心值未必来自同一次分析，逐项比较不对称误差。 | [题面](https://play.bohrium.com/challenge/challenge-f4bca185) |
| [纳米出版](projects/nanopub-ledger/README.md) [离线页](projects/nanopub-ledger/examples/inspect.html) | 把带物理量、来源和方法的单条测量导出为四个 RDF 命名图。 | [题面](https://play.bohrium.com/challenge/product-arena-09-0e8befd4) |
| [文献知识图谱](projects/claim-graph/README.md) [离线页](projects/claim-graph/examples/inspect.html) | 追踪关系的样本范围，分开直接使用、明确排除和转述。 | [题面](https://play.bohrium.com/challenge/product-arena-10-760d1a0b) |
| [学术论文写作](projects/manuscript-evidence/README.md) [离线页](projects/manuscript-evidence/examples/review.html) | 同一张数据表更换纳入条件，检查均值不变时正文分母是否及时更新。 | [题面](https://play.bohrium.com/challenge/challenge-308a6fdc) |
| [资料库归档与恢复](projects/library-recovery/README.md) | 从副本恢复原路径，核对别名和哈希，保留用户后续编辑。 | [题面](https://play.bohrium.com/challenge/challenge-2bfd9194) |
| [科研知识库问答](projects/library-answers/README.md) | 同一准确率在两个版次中对应不同增益，按页、版次和授权核对。 | [题面](https://play.bohrium.com/challenge/challenge-80dd5ddc) |
| [深度研究](projects/research-inquiry/README.md) | 撤去来源后重算证据支持，区分少了支持、少了反例和上游失效。 | [题面](https://play.bohrium.com/challenge/agent-f8fb8bda) |
| [前沿趋势分析](projects/trend-audit/README.md) [离线页](projects/trend-audit/examples/explore.html) | 在 4,551 条 ACL 出版记录上切换术语口径，解释数量与占比为何相反。 | [题面](https://play.bohrium.com/challenge/challenge-073af7d3) |
| [统计分析与解释](projects/statistical-analysis/README.md) [离线页](projects/statistical-analysis/examples/intervals.html) | 对照逐项与同时区间，检查事后选取显著结果的风险。 | [题面](https://play.bohrium.com/challenge/challenge-c0e1e220) |
| [多步骤数据分析](projects/analysis-pipeline/README.md) [离线页](projects/analysis-pipeline/examples/explore.html) | 对照按行和按共同配方的混凝土强度差，从原表追至图表和分析报告。 | [题面](https://play.bohrium.com/challenge/agent-6aefb2fd) |
| [论文转学术演示稿](projects/paper-slides/README.md) [离线页](projects/paper-slides/examples/inspect.html) | 同一张论文表中两处数值相同，按行、列和指标绑定到幻灯片。 | [题面](https://play.bohrium.com/challenge/ppt-c7b80f0d) |
| [学术演示稿编辑](projects/deck-revisions/README.md) [离线页](projects/deck-revisions/examples/inspect.html) | 按播放顺序定位目标，分别检查正文、讲稿与未授权更改的页面。 | [题面](https://play.bohrium.com/challenge/ppt-6ad93034) |
| [实验方案设计](projects/design-trial/README.md) [离线页](projects/design-trial/examples/grids.html) | 在固定求值预算内分配验证网格，展示会同时骗过多个网格的反例。 | [题面](https://play.bohrium.com/challenge/challenge-cf1995b5) |
| [方案可行性评估](projects/feasibility-check/README.md) | 将预算、预约及资源冲突映射到可复算排期，区分无解与搜索未完成。 | [题面](https://play.bohrium.com/challenge/challenge-2e2c5820) |
