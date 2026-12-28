# 好任务

将科研论文、表格与图注拆成纳米出版物/原子断言时，常见四类失真是：复合句整段打包导致无法单独判真假、把"未发现显著差异"标成"相等"或将相关标成因果、拼凑互不相邻的短句伪造引文，以及混淆生成者与论文作者归属或擅自补猜 DOI。本作品保障每条断言粒度原子、条件/极性/模态完备、证据定位最短且可独立回查。

# 好作品

本 Skill 采用「契约优先 + 双件套直读工具（warn-first 审计）+ 离线 N-Quads 导出器」架构：

1. **`SKILL.md`**：定义契约优先流程、版次与观察期分离、单谓词原子拆分、非拼接最短短引、冲突并列与四图结构（`assertion`/`head`/`provenance`/`pubinfo`）离线交付规范。
2. **`scripts/inspect_inputs.py`**（直读输入体检，纯标准库）：一条命令扫描 `/input` 中 JSON/文本/RDF/PDF 清单、DOI 集合与 `case.json` 契约键。
3. **`scripts/audit_output.py`**（warn-first 直出契约审计，纯标准库）：**仅对可证实的契约错误返回 exit code `1`**（缺失输出、非法 JSON/`NaN`、`case_id` 错配、`output_contract` 缺键或错型/错枚举、字面占位符）；断言/谓词、溯源/短引与条件/极性/冲突信号以 `warnings` 输出（exit `0`）。
4. **`emit.py`（保留原有离线序列化核心，详见 `METHOD.md`）**：对十进制表格测量核对数字与字段一致性并生成离线 N-Quads。
5. **`scripts/validate_nanopub.py`**（三图/四图纳米出版物结构与标识符校验器，纯标准库）：校验 JSON 与 N-Quads（`.nq`/`.trig`）的 `head`/`assertion`/`provenance`/`pubinfo` 命名图完整性、URI/DOI 语法、**ORCID ISO-7064 Mod 11-2 校验位**、重复断言 ID 及悬空前提引用链。
6. **`references/RUBRIC_AND_CHECKLIST.md`**：沉淀评分映射、核查表与最小调用示例。

适用条件：纯 UTF-8 文本 Skill，零强制第三方依赖；纯本地离线执行，不触发任何外部发布。

# 好效果

- **本地单元测试与故障注入验证**：`pytest -v -p no:cacheprovider tests` 全部通过，覆盖既有 `test_emit.py`、B5 契约测试，以及 Round-3 `test_r3_nanopub.py`（四图结构完整性、ORCID Mod 11-2 校验位正反用例、URI/DOI 畸形与悬空前提 ID 检出）。
- **诚实边界**：以上为本地确定性测试验证，不含平台隐藏测试集成绩；真实 Base Agent vs Skill Agent 增益以 Harbor 评测为准。
