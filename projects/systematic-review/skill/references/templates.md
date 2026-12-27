# 系统性文献综述可复用模板库

本模板库供 Agent 与科研人员在不同学科主题下快速冻结方案、执行双阶段筛选、开展质量评价与冲突边界审计。所有占位内容仅作结构模板。

---

## 1. PICO / PECO 问题拆解与布尔检索式模板

### 1.1 结构化问题拆解

| 要素 | 填写要求 | 示例（占位） |
| --- | --- | --- |
| **P** (Population / Problem) | 研究对象、数据集、疾病/物理问题及边界条件 | 2D steady-state Darcy flow / Adult T2DM patients |
| **I / E** (Intervention / Exposure) | 核心方法、干预措施或暴露因素 | Physics-informed neural operator / Drug A |
| **C** (Comparator) | 对照基线或标准方法（须同条件或同试验对照） | Data-only FNO / Placebo or Standard Care |
| **O** (Outcome) | 明确指标定义、方向与单位 | Relative L2 error (ratio or %); HbA1c change (%) |
| **S** (Study Design) | 允许与排除的研究类型 | Peer-reviewed empirical benchmarks / RCTs; exclude reviews |
| **T / L** (Time / Language / Scope) | 检索时间窗、语言、给定语料或数据库边界 | 2020–2026; English; bounded corpus or PubMed+arXiv |

### 1.2 分段检索式溯源记录模板

构造布尔检索式时按概念块拆写，注明**受控词（MeSH / Emtree / Subject）+ 同义自由词 + 字段标签 + 分段意图**：

```text
Block 1 (Problem/Population): ("term A"[Title/Abstract] OR "synonym A1"[Title/Abstract] OR "Controlled Term"[MeSH])
  -- 意图：锁定目标问题/人群，覆盖常见缩写与异名
Block 2 (Intervention/Method): ("method X"[Title/Abstract] OR "variant X1"[Title/Abstract])
  -- 意图：覆盖核心方法及其不同命名表述
Block 3 (Comparator/Outcome): ("baseline Y"[Title/Abstract] OR "metric Z"[Title/Abstract])
  -- 意图：限定关键对照与可量化结局（若查全优先可留待筛选阶段）
Combined: (Block 1) AND (Block 2) AND (Block 3)
Filters: Date = YYYY-MM-DD to YYYY-MM-DD; Language = English; Type = Original Articles
Status: observed (with exact hit count & run date) | prospective (planned, not yet executed)
```

---

## 2. 条款化纳排规则与优先级裁决模板

当一条记录同时触及多条排除条款时，按**优先级序号从低到高（1 为最高）**登记主排除理由，避免不同审查者对同一文献填写不一致的 `rule_id`。

| 优先级 | 阶段 | 规则 ID | 决定 | 判定条款（可操作定义） |
| ---: | --- | --- | --- | --- |
| 1 | `title` | `T-EX-TYPE` | `exclude` | 二手综述、社论、评论、学位论文摘要或非原始实证研究 |
| 2 | `title` | `T-EX-POP` | `exclude` | 研究对象/问题与协议 P 不符（明确不涉及目标任务/人群） |
| 3 | `title` | `T-EX-INT` | `exclude` | 未涉及协议规定的干预/方法或核心暴露因素 |
| 4 | `title` | `T-PEND` | `pending` | 题录元数据严重残缺且无摘要，无法做出题录判定 |
| 5 | `title` | `T-IN` | `retain` | 满足或可能满足协议条件，进入全文获取与复核（存疑即保留） |
| 1 | `full` | `F-PEND-ACC` | `pending` | 全文未获取（`not_fetched`）、不可获取（`unavailable`）或仅获部分文本（`partial`）；**严禁归入排除** |
| 2 | `full` | `F-EX-DUP` | `exclude` | 经全文核对确认为同研究重复发表且无新增独立数据（优先归并至同一 `study_id`） |
| 3 | `full` | `F-EX-COMP` | `exclude` | 缺少协议要求的同实验/同条件对照或关键结局数据不可提取 |
| 4 | `full` | `F-EX-DES` | `exclude` | 研究设计、时间范围或实验协议不符合冻结条款 |
| 5 | `full` | `F-IN` | `include` | 完整核查全文后满足全部纳入条款，具备可定位的原始或明确溯源数据 |

---

## 3. 质量评价 / 偏倚风险 (RoB) 量表参考

每项维度仅取 `met`（低风险/满足）、`concern`（存在疑虑/高风险）、`unclear`（未报告/信息不足，**不等于高风险**），且必须附原文页码/章节/表号定位，并在综合结论中说明偏倚风险对结论稳健性的影响。

### 3.1 临床干预研究（参考 Cochrane RoB 2）
1. `randomization`：随机序列生成与分配隐藏（如区组随机、中心隐藏）。
2. `deviations`：偏离既定干预措施与盲法执行（受试者/研究者盲法、ITT 分析）。
3. `missing_outcome`：结局数据完整性与失访处理。
4. `measurement`：结局测量方式客观性与评估者盲法。
5. `selective_reporting`：是否与预先注册方案一致、有无选择性报告结局。

### 3.2 观察性/流行病学研究（参考 ROBINS-I / NOS）
1. `confounding`：关键混杂因素识别与控制（匹配/分层/多变量校正）。
2. `selection`：研究对象入选偏倚与暴露分类准确性。
3. `outcome_assessment`：结局判定盲法、客观性与随访时长充分性。
4. `missing_data`：缺失数据比例与敏感性分析。

### 3.3 计算科学 / 工程基准实证研究
1. `split_and_leakage`：训练/验证/测试划分明确，无数据泄漏或测试集调参。
2. `fair_contrast`：核心方法与基线在相同数据、网格/预算与硬件口径下比较。
3. `metric_definition`：指标数学公式、归一化方式与单位清晰可复算。
4. `variance_and_seeds`：是否报告多种子/多次重复的均值与方差/区间（区分种子波动与研究间方差）。

---

## 4. 冲突证据与不确定性边界核对清单

在形成最终综合结论前逐项自查：
1. **真冲突 vs 伪冲突**：两条相反结论是否具有相同的 `(outcome, metric, design, unit)`、干预/对照与实验条件？若条件不同（如 ID vs OOD、不同剂量/随访期/分辨率），应解释为**条件依赖或异质性**，不可标为 `conflict`。
2. **重复计数核查**：新论文转载旧基线表（`origin_type: "reused"`）或同一研究拆发多篇报告（预印本+期刊+勘误）是否已被归并至同一 `origin_study`？
3. **三层证据边界**：明确区分（a）**材料直接事实**（`supported` + 原文定位）、（b）**范围内合理推断**（`inference`）、（c）**无法确定与研究空白**（`uncertain` + `coverage`/`bias`/`gaps`）。
4. **可复现性自查**：检索式原文、日期、筛选记录与排除理由、RoB 定位、证据表定位、PRISMA 守恒等式全部可独立复算。
