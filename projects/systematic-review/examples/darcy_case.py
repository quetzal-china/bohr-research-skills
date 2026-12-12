"""Frozen public records and table cells for the bounded Darcy review."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent
QUALITY = ("split", "contrast", "metric", "variance")
FNO_TITLE = "Fourier Neural Operator for Parametric Partial Differential Equations"


def record(key, report, search, title, version, url, duplicate=None):
    row = {"id": key, "report_id": report, "search_id": search,
           "title": title, "version": version, "url": url}
    if duplicate:
        row["duplicate_of"] = duplicate
    return row


def decision(state, rule, explanation, location):
    return {"decision": state, "rule_id": rule, "reason": explanation,
            "locator": location, "reviewer": "Codex source review"}


def report(key, label, title, full=None):
    result = {"id": key, "label": label, "study_id": f"S-{key}", "primary_record": f"R-{key}",
              "title_screen": title}
    if full:
        result["full_screen"] = {**decision(*full[:4]), "access": full[4]}
    return result


def title(loc="题名与摘要"):
    return decision("retain", "T1", "原始研究，可能有二维 Darcy 的 FNO 数值对照。", loc)


def include(location):
    return "include", "F1", "查到符合任务范围的同实验基线对照。", location, "read"


def pair(identifier, report_id, metric, design, test, locator, method, baseline, values, unit="ratio"):
    outcome = {"Residual MSE": "方程残差", "Training memory": "资源用量"}.get(metric, "解预测误差")
    return {"id": identifier, "report_id": report_id, "record_id": f"R-{report_id}",
            "origin_study": f"S-{report_id}", "origin_type": "original", "outcome": outcome,
            "metric": metric, "design": design, "unit": unit, "conditions": test, "location": locator,
            "intervention": method, "comparator": baseline,
            "intervention_value": values[0], "comparator_value": values[1]}


def quality(report_id, items):
    return [{"report_id": report_id, "record_id": f"R-{report_id}", "dimension": dimension,
             "judgment": judgment, "location": position, "rationale": note}
            for dimension, (judgment, position, note) in zip(QUALITY, items, strict=True)]


def finding(key, scope, text, refs, kind="supported"):
    return {"id": key, "scope": scope, "finding": text, "kind": kind, "evidence_ids": refs}


def packet():
    return {
        "case_id": "darcy-fno-bounded-2026-12", "status": "partial",
        "protocol": {
            "version": "1.1", "question": "在有限的二维稳态 Darcy 文献快照里，与 FNO 对照的数值误差结果在哪些条件下成立？评估设计能否横比？",
            "scope": "2020–2026 英文公开原始研究；二维 Darcy 系数到稳态解；存在 FNO 的同实验数值对照。公开快照为定向发现的七份报告。",
            "stop_rule": "回取首次锁定的五份全文；补充查询所得最新候选只进入题录队列，保留待查。",
            "rules": [
                {"id": "T1", "stage": "title", "decision": "retain", "reason": "可能有二维稳态 Darcy 的 FNO 对照"},
                {"id": "T2", "stage": "title", "decision": "exclude", "reason": "二手综述，不是原始研究报告"},
                {"id": "F1", "stage": "full", "decision": "include", "reason": "读到同实验的 FNO 数值对照"},
                {"id": "F2", "stage": "full", "decision": "exclude", "reason": "核对全文未见目标对照的成对数值"},
                {"id": "F3", "stage": "full", "decision": "pending", "reason": "全文未进入本次核查快照"},
            ],
            "searches": [
                {"id": "Q-A", "database": "Web search + arXiv PDF", "date": "2026-12-12",
                 "query": "FNO Li Fourier Neural Operator parametric Partial Differential equations Table 1 Darcy relative L2 0.0108 0.0098 arxiv 2010.08895",
                 "filters": "目标记录回取；锁定早期基线 FNO 的 arXiv 文本。", "status": "observed"},
                {"id": "Q-B", "database": "Web search + arXiv PDF", "date": "2026-12-12",
                 "query": "PDEBench Takamoto FNO 2D Darcy nRMSE table 2210.07182 arxiv; U-NO U-shaped neural operators Darcy relative L2 2d arxiv 2204.11127 PINO Darcy Table comparative relative errors",
                 "filters": "按记录的论文标题与标识复查；观察到同一 FNO 记录再次命中。", "status": "observed"},
                {"id": "Q-C", "database": "Web search + TU Delft repository + arXiv", "date": "2026-12-12",
                 "query": "arxiv PINO Physics Informed Neural Operator 2111.03794 Darcy FNO relative L2 Table 3 Darcy",
                 "filters": "筛选原始 PINO、自训练对照及二手综述题录。", "status": "observed"},
                {"id": "Q-D", "database": "Web search + arXiv version history", "date": "2026-12-12",
                 "query": "Physics-Informed Laplace Neural Operator for Solving Partial Differential Equations DOI Darcy PILNO; 2010.08895v1 arxiv Fourier Neural Operator v2 2020 date PDEBench",
                 "filters": "题录版本补查。仅最新候选的摘要进入此快照，待全文。", "status": "observed"},
            ],
            "quality_dimensions": list(QUALITY),
        },
        "records": [
            record("R-FNO", "FNO", "Q-A", FNO_TITLE, "arXiv:2010.08895v3", "https://arxiv.org/pdf/2010.08895v3"),
            record("R-FNO-AGAIN", "FNO", "Q-B", FNO_TITLE, "arXiv:2010.08895v3", "https://arxiv.org/pdf/2010.08895v3", "R-FNO"),
            record("R-FNO-V1", "FNO", "Q-D", FNO_TITLE, "arXiv:2010.08895v1", "https://arxiv.org/abs/2010.08895v1"),
            record("R-PDE", "PDE", "Q-B", "PDEBench: An Extensive Benchmark for Scientific Machine Learning",
                   "arXiv:2210.07182 PDF", "https://arxiv.org/pdf/2210.07182"),
            record("R-UNO", "UNO", "Q-B", "U-NO: U-shaped Neural Operators", "TMLR author PDF via arXiv:2204.11127",
                   "https://arxiv.org/pdf/2204.11127"),
            record("R-PINO", "PINO", "Q-C", "Physics-Informed Neural Operator for Learning Partial Differential Equations",
                   "arXiv:2111.03794 PDF", "https://arxiv.org/pdf/2111.03794"),
            record("R-DELFT", "DELFT", "Q-C", "Can Physics-Informed Training Improve Neural-Operator Data Efficiency?",
                   "TU Delft repository research report", "https://repository.tudelft.nl/file/File_2ef614e3-4424-4fd2-850d-797386ba7efa?preview=1"),
            record("R-REVIEW", "REVIEW", "Q-C", "Physics-informed neural networks and neural operators for PDEs: A review of architectures, training pathologies, and method selection",
                   "ScienceDirect PII S0893608026010968", "https://www.sciencedirect.com/science/article/pii/S0893608026010968"),
            record("R-PILNO", "PILNO", "Q-D", "Physics-Informed Laplace Neural Operator for Solving Partial Differential Equations",
                   "JCP abstract DOI:10.1016/j.jcp.2026.115291", "https://www.sciencedirect.com/science/article/abs/pii/S0021999126006406"),
        ],
        "reports": [
            report("FNO", "Li 等原始 FNO", title(), include("§5.2 与附录表4 / PDF p15")),
            report("PDE", "Takamoto 等 PDEBench", title(), include("§4、附录 D.4、表8 / PDF p31")),
            report("UNO", "Rahman 等 U-NO", title(), include("§4.4、表1 与表2 / PDF p9")),
            report("PINO", "Li 等原始 PINO", title(),
                   ("include", "F1", "§3 确认 FNO 骨干。表1给出 Darcy 的纯数据与数据加 PDE 损失成对误差。表2为另一项对照。",
                    "§3 / PDF p7、§4.1 表1 / PDF p12", "read")),
            report("DELFT", "TU Delft 数据效率研究报告", title(), include("图2、表4a / PDF p10；表5a / PDF p21")),
            report("REVIEW", "架构和训练方法综述",
                   decision("exclude", "T2", "题名和摘要表明为二手综述，未作为本例原始研究。", "ScienceDirect 题名与摘要")),
            report("PILNO", "2026 Journal of Computational Physics 最新候选", title("ScienceDirect 摘要"),
                   ("pending", "F3", "已发现真实题录，本例尚未回取该版本全文；保留待审而不定为不合格。",
                    "DOI 落地页摘要", "not_fetched")),
        ],
        "quality": [
            *quality("FNO", [
                ("met", "§5.2", "说明同网格训练测试和训练、测试数。"),
                ("met", "表4", "FNO 与 PCANN 位于相同网格列。"),
                ("met", "§5 与表4", "以相对误差报告，抽取无量纲原值。"),
                ("unclear", "表4", "所抽取表格未给逐列跨随机种子方差。"),
            ]),
            *quality("PDE", [
                ("met", "§4；附录 D.4", "给出数据生成条件与评测分割。"),
                ("met", "表8", "在相同 β 与指标行并列 U-Net 和 FNO。"),
                ("met", "附录 E", "明确区分 nRMSE 和边界等指标。"),
                ("unclear", "表8", "所抽取 Darcy 基线表为点值。"),
            ]),
            *quality("UNO", [
                ("met", "§4.4", "2,000 个模拟中 250 个用于测试，并有验证选权重。"),
                ("met", "表1、表2", "比较相同训练/测试分辨率条件。"),
                ("met", "表1、表2表注", "误差以百分数报告；超分辨率无需再训练。"),
                ("concern", "§4.3、表1、表2", "一般实验说明三次重复，表2数值没有逐格不确定性。"),
            ]),
            *quality("PINO", [
                ("met", "§4.1 / PDF p12", "说明训练 1000 个低分辨率实例及 500 个测试实例。"),
                ("met", "§3 / PDF p7，表1 / PDF p12", "共同 FNO 骨干上比较是否加入 PDE 损失。"),
                ("concern", "表1与其前段 / PDF p12", "表头 low、2×、4× 与文中 11、61、211 网格未表述为同一倍率口径，保留原列名。"),
                ("met", "§4.1 / PDF p12", "说明 Darcy 误差的均值与标准误基于 500 个测试实例。"),
            ]),
            *quality("DELFT", [
                ("met", "图2、§4.4、附录 D", "区分同分布的标注量和平移后的 β=0.1。"),
                ("met", "表4a、表5a", "固定标注量分别比较相同 FNO 骨干上的两个目标。"),
                ("met", "表4a、表5a表注", "相对 L2 衡量预测，PDE 残差 MSE 衡量一致性。"),
                ("concern", "图2、表5a表注", "报告三种子，方差是种子间波动，不能解释为独立研究间方差。"),
            ]),
        ],
        "evidence": build_cells(),
        "summaries": [
            finding("M1", "固定网格 · 原始 FNO", "原始 FNO 表4在抽取的两个同分辨率端点均低于 PCANN；这个结果的基线和任务条件可复核。",
                    ["FNO-85", "FNO-421"]),
            finding("M2", "固定网格与超分辨率 · U-NO", "U-NO 表1 两个网格端点的误差低于同表 FNO；表2的零样本跨网格对照也较低。超分辨率与同网格结果分别呈现。",
                    ["UNO-85", "UNO-421", "UNO-SR"]),
            finding("M3", "PDEBench 的同参数比较", "β=1.0 时 U-Net 的 nRMSE 为 0.033，FNO 为 0.064。PDEBench 的 nRMSE 与其它论文报告的相对误差保留为单独分组。",
                    ["PDE-1", "FNO-85", "UNO-85"]),
            finding("M4", "数据效率及参数转移 · TU Delft",
                    "在 400 个标注样本条件，加入物理残差训练后同分布相对 L2 从 0.160 降到 0.088，转移到 β=0.1 时由 7.782 到 7.834。转移下残差 MSE 从 2782 到 32，说明该设置中更低残差与更低解误差可以分离。",
                    ["DE-ID-400-L2", "DE-OOD-400-L2", "DE-OOD-400-RES"]),
            finding("M5", "跨研究结论",
                    "这组观测不足以给模型做全局顺序。控制条件、比较对象、指标或训练集不同；缺少统一方差和独立重复。下一步优先补查 PILNO 并统一实验定义。",
                    [], "uncertain"),
            finding("M6", "FNO 骨干物理损失 · 原始 PINO",
                    "表1 Darcy 的三列均显示加入 PDE 损失时误差更小。表2只比较 DeepONet 和 PINO，不能用表2复算本文 FNO 骨干比较。原表中的倍率标签按原样登记。",
                    ["PI-LOW", "PI-2X", "PI-4X"]),
        ],
        "uncertainty": {
            "coverage": "仅是七份定向发现候选的有限快照，五份报告纳入，一份正文未核。无法据此估计查全率。",
            "bias": "作者团队可能复用常见 Darcy 数据族；多个分辨率或标注量来自同报告。存在数据集依赖、筛选者单一和出处选择偏倚。",
            "gaps": "需核查 PILNO 全文与新研究，补齐每项共同拆分、指标归一化和跨随机种子可比区间。现有证据不支持汇总效应。",
        },
        "change_records": [
            {"version": "1.1", "reason": "为后续版本与题录补查保留候选。原纳排与质量量表保持有效。"},
            {"report_id": "PINO", "previous": "exclude", "current": "include",
             "reason": "独立复核找到表1的 FNO 骨干对照。初筛只留意了表2，按原规则纠正。", "locator": "§3 / PDF p7；表1 / PDF p12"},
        ],
    }


def build_cells():
    locations = {
        "FNO": "表4 / PDF p15",
        "UNO": "表1 / PDF p9",
        "DE-ID": "表4a / PDF p10",
        "DE-OOD": "表5a / PDF p21",
    }
    rows = []
    for resolution, values in ((85, (0.0108, 0.0299)), (421, (0.0098, 0.0299))):
        rows.append(pair(f"FNO-{resolution}", "FNO", "Relative error", "同网格固定拆分", f"s={resolution}",
                         locations["FNO"], "FNO", "PCANN", values))
    for resolution, values in ((85, (0.73, 0.87)), (421, (0.57, 0.78))):
        rows.append(pair(f"UNO-{resolution}", "UNO", "Relative error", "同网格固定拆分", f"s={resolution}",
                         locations["UNO"], "U-NO†", "FNO", values, "%"))
    rows.append(pair("UNO-SR", "UNO", "Relative error", "零样本网格转移", "s=85 训练，s=421 测试",
                     "表2 / PDF p9", "U-NO†", "FNO", (8.3, 23.9), "%"))
    rows.append(pair("UNO-MEM", "UNO", "Training memory", "报告内资源测量",
                     "单训练实例反传，表1按多种分辨率报告平均值",
                     locations["UNO"], "U-NO†", "FNO", (166, 214), "MB"))
    rows.append(pair("PDE-1", "PDE", "nRMSE", "同参数独立评价", "β=1.0",
                     "表8 / PDF p31", "U-Net", "FNO", (0.033, 0.064)))
    for key, column, values in (("LOW", "low", (5.23, 5.41)), ("2X", "2×", (1.56, 9.01)), ("4X", "4×", (1.58, 9.46))):
        rows.append(pair(f"PI-{key}", "PINO", "Solution error", "低网格数据配高网格物理损失",
                         f"列 {column}；沿用原表标签；1,000 个低分辨率训练样本",
                         "表1 / PDF p12", "FNO 数据+PDE", "FNO 仅数据", values, "%"))
    for label, design, entries in (
        ("DE-ID", "标注样本量同分布比较", [(20, .201, .228, 132, 5334), (400, .088, .160, 29, 2849), (2000, .065, .132, 20, 2841)]),
        ("DE-OOD", "标注样本量参数转移", [(20, 7.464, 7.665, 133, 5282), (400, 7.834, 7.782, 32, 2782), (2000, 7.837, 7.890, 22, 2786)]),
    ):
        for count, pino, fno, pres, fres in entries:
            info = f"n={count}，ρ=0.1，三种子；" + ("β=0.1 转移" if label == "DE-OOD" else "同分布拆分")
            rows.append(pair(f"{label}-{count}-L2", "DELFT", "Relative L2", design, info, locations[label],
                             "PINO", "FNO", (pino, fno)))
            rows.append(pair(f"{label}-{count}-RES", "DELFT", "Residual MSE", design, info, locations[label],
                             "PINO", "FNO", (pres, fres), "reported MSE"))
    return rows
