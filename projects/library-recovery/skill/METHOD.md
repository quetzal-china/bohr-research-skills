# 归档与取回

Python 3.10+ 标准库。以下命令在 Skill 目录运行。用实际新路径替换示例。脚本不会上传、移动或删除源文件。只在操作者独占、没有不可信并发修改的目录使用。下列命令均输出 JSON，若留存标准输出，请选新日志路径并确保编码为 UTF-8。

## 最小调用

示例授权输入 root 中只有一份 note.txt，内容自选。将文件名和授权替换成自己的记录后，保存为 plan.json。

```json
{
  "scope": "project-internal",
  "retention": "follow the project policy",
  "files": [
    {"path":"note.txt","allow":true,"target":"notes/01.txt",
     "fields":{"category":["note","register row 1"]}}
  ]
}
```

```sh
python vault.py inventory root
python vault.py capture snapshot root plan.json
```

inventory 仅读目录项及系统属性，必须已获准枚举。输出可作计划草稿。scope 初值为空，所有 allow 初值 false。填入单一权限域、逐项核准复制范围和目录映射。授权是使用前提，脚本不能核实填写者的身份或自动推断机构策略。没有读取与归档权限的文件不提供内容，只在获准时登记例外。不要把更高权限文件放入同一库。

正常示例会得到 1 条 archived、1 个对象和 64 位十六进制 pin。保存该值到可信的独立位置。下列 PIN 替换为收据的实际值，不能在每次核验时从待核库重新生成。

```sh
python vault.py verify snapshot PIN
python vault.py project snapshot PIN catalog
python vault.py find snapshot PIN note
python vault.py restore snapshot PIN recovered
```

project 将产生 catalog/notes/01.txt，restore 将产生 recovered/note.txt，字节应与原件完全相同。第二次取回相同文件显示 intact。find 对源路径和登记字段执行大小写无关的字面子串检索，不扫描论文全文。若需按题设导出或重建索引，先验证对象，再据 index.json 中的 path、target、sha256、metadata、predecessor 生成题设要求的表。

## 清单语义

- path 与 target 用正斜杠相对路径。默认 target 等于 path。路径必须可携带，不能有绝对路径、父级跳转、Windows 特殊设备名、链接或特殊节点。重复源路径记失败。目标名经 NFC 与 casefold 可能碰撞的条目均保持待决，重新命名需按工单另做新计划。目录和文件前缀冲突可能导致其中一项失败，请查看逐项记录。
- fields 下每一项放两个非空字符串，依次为值、定位，如出版物 DOI 加来源表行号。无出处的字段不入索引。有可信的已知哈希时加 sha256，值为小写十六进制，源文件不符即跳过。
- predecessor 可写 ["old/report.txt","administrative","history row 5"]。第二项也可填 publication。前版必须在本清单更早的位置且确实归档，缺证据时标 lineage_review，不生成虚假关系。报告的 bytes_changed 只说明字节是否不同。保留完整版本历史表和差异说明时另附原工单所需字段及原文位置。
- 保留期限为申明值，不自动执行删除。mode 与 modified_ns 是观测记录，不能代替实际 ACL、访问授权或时间线。恢复重建普通文件字节和父目录，不承诺恢复空目录、文件所有权、ACL 或扩展属性。接收端先配置适当权限，所有权和权限另行核验。

## 正常恢复与失败恢复

每次 capture 选择新目录，不能在半成品内重建。先生成 index.json，再把收据和授权域内的恢复基准独立存放。索引中的数字 entry 从 1 开始。not_authorized 只记录序号。对象路径为 objects/ 加哈希。索引 pin 和逐对象 SHA-256 可检测变化，但不能取代签名或访问控制。

支持同一受信工作树的重复 project 和 restore。先写同目录临时文件，核验后用本地硬链接原子发布，再撤销临时名字。不会链接源文件或把已恢复副本硬链接到归档本体。需要支持硬链接的目标文件系统。已有不同内容返回 conflict；保留现场文件，在全新目录重试。单项 failed 时可检查路径、介质、空间或权限。对象损坏时隔离其所有别名，从可信备份补齐后再核验。索引损坏立即停止该库的恢复。中途被强制停止时可能留有临时文件，不自动清理旧目录。捕获和投影会多次读取文件，预留对象总量、物化副本、恢复副本与一个最大文件的临时空间，并另计索引和文件系统开销。未授权、冲突、未决或失败时查看 partial 以及每条明细。空批次不视为完成。

