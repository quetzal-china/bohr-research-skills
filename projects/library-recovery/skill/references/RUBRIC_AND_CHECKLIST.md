# 科研资料库与文件管理：失效模式核对表与恢复决策矩阵

本参考文档总结科研资料落库、权限域隔离、版本链管理、迁移交接与还原演练的高频失效点、处置规范及最小合成调用示例。

## 1. 高频失效模式与本 Skill 防护

| 编号 | 基础 Agent 常见失效 | 本 Skill 强制护栏 | 核验方式 |
| --- | --- | --- | --- |
| F1 | **只给分类建议，未真正落地目录/归档或未校验副本** | 实际生成实体目录或演练恢复，重读每个目标路径核对 SHA-256 | `audit_output.py --delivered` 核查实体存在 |
| F2 | **同名文件直接覆盖，破坏版本链或覆盖协作者现场修改** | 同名异字节分路径保留；`project`/`restore` 遇已改动目标保留现场稿并记冲突 | 检查 `vault.py` 冲突状态与原件字节 |
| F3 | **静默跳过无权限目录、损坏文件、特殊字符名或符号链接** | `inspect_vault_inputs.py` 显式列出全部跳过/失败/异常项，单项失败隔离 | 核查 `anomalies_by_type` 与状态统计 |
| F4 | **跨权限域共享哈希去重库，把同字节当作授权** | 权限域严格隔离；未授权项默认拒绝，不跨域共享对象池或索引 | 检查每域独立清单与授权字段 |
| F5 | **凭文件名猜作者/年份/项目号，或把时间戳当正式版判据** | 字段必附出处与定位，行政修订号与发表版本分列，缺失留空 | 审查元数据出处定位与 `uncertainty` |
| F6 | **报告把“仅计划”写成“已恢复”或遗漏 `output_contract` 键** | 未执行操作标 `planned`；交付前用 `audit_output.py` 校验契约与哈希 | `audit_output.py --case` 退出码 0 |

## 2. 权限域、版本与故障恢复决策矩阵

| 场景 | 正确处置 | 禁止行为 |
| --- | --- | --- |
| 仅允许列名、不可读内容 | 使用 `inspect_vault_inputs.py --list-only` 或 `vault.py inventory` 输出计划草稿 | 禁止读取未授权文件内容 |
| 异路径同字节（授权别名） | 内容对象可按 SHA-256 共享，原路径/来源/版本链分别保留 | 禁止合并掉来源路径或跨权限域共享 |
| 同名异字节（如修订版 v1/v7） | 分别保存实体文件并记录行政修订号与发表版本差异 | 禁止按文件名或时间戳覆盖旧版 |
| 归档对象损坏或哈希不符 | `verify` 标出损坏对象与受影响路径，隔离故障并恢复其余完好路径 | 禁止静默忽略或宣告全部完成 |
| 还原目标已被协作者现场修改 | 保留现场改动内容，将冲突写入日志，必要时恢复到新隔离目录 | 禁止无授权覆盖协作者改稿 |

## 3. 最小调用示例（合成演示，非正式案例结果）

```sh
# Step 1: 一步只读盘点授权目录（示意命令）
python inspect_vault_inputs.py --source ./sample_materials --out /tmp/inspect.json

# Step 2 (可选): 归档、投影与独立空目录恢复演练（示意命令）
python vault.py capture /tmp/plan.json /tmp/vault --pin /tmp/pin.txt
python vault.py restore /tmp/vault /tmp/restore-drill --pin /tmp/pin.txt

# Step 3: 对最终交付的 result.json 执行契约与哈希审计（示意命令）
python audit_output.py --case ./sample_case.json --output /tmp/result.json --materials ./sample_materials --delivered /tmp/restore-drill
```

**示意输出（合成示例，非正式测评结果）**：
```json
{
  "status": "PASS",
  "error_count": 0,
  "warning_count": 0,
  "fix_items": [],
  "warnings": []
}
```
