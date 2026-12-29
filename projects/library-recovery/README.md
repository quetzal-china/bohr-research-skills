# 科研资料库的交接与灾后取回

把一个已授权的目录归档，换个位置重新打开它。在接收方还原每个版本和别名，保留现场改稿。一个归档对象出错时，先找出哪些路径受影响，再取回其余内容。

[Agent 工作流](skill/SKILL.md) · [清单格式与最小调用](skill/METHOD.md) · [复验脚本](examples/demo.py)

## 先跑一次离线移交

使用 Python 3.10+ 和支持硬链接的本地文件系统。核心和示例只用标准库，单元测试另需 pytest。示例目录须为新路径。

```sh
python examples/demo.py --out trial
python tools/pack_check.py
python -m pytest -v
```

默认创建四张自编来源卡片，增加一个同内容异名副本和一条无复制授权的控制项。所有改动与损坏实验都发生在新建的演示树中。不提供 --out 时自动使用临时目录。

| 想核实的事 | 查看 trial 下的文件 | 预期 |
|---|---|---|
| 授权批次原始路径与摘要 | reference.json | 五个路径，由演示程序在归档之前另行计算 |
| 哪些副本指向同一份内容 | snapshot/index.json | 四个唯一对象，别名保留，未授权项只写序号 |
| 按工作目录交付 | managed-tree 和 project.json | 五份物化文件，与归档对象互相独立 |
| 取回原目录 | restore.json 和 repeat.json | 首次五个路径已核对，重跑已有五份不再写入 |
| 协作者先改了一个文件 | conflict.json | 一项冲突，原地保留修改，另外四项完整 |
| 一份对象被损坏 | damage.json 和 salvaged | 两个引用路径均拦截，另三项恢复成功 |

示例运行结束时，restored 内已经模拟过一次编辑，transferred 内已经模拟过一次损坏。要复查最早的完整恢复状态，请从保持完好的 snapshot 取回到新目录。例如取 receipt.json 中 pin 的值替换下方 PIN。

```sh
python skill/vault.py verify trial/snapshot PIN
python skill/vault.py restore trial/snapshot PIN fresh-copy
```

## 用原始 PDF 与 XML 复核

将以下四个公开文件保存到 originals，按表中名称存放。它们不随项目分发。下表是实测版本的 SHA-256，书目库会更新，新下载的内容可能有差异。原件模式按给定文件名标记来源，下载和哈希需先核对。

| 来源与文件名 | SHA-256 |
|---|---|
| [Attention Is All You Need v1 · v1.pdf](https://arxiv.org/pdf/1706.03762v1) | 0a9bff1be3575cf9fe26a4a3d3a9175bc791ecec90de8b9deba4cff75d2b9476 |
| [同文 v7 · v7.pdf](https://arxiv.org/pdf/1706.03762v7) | bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697 |
| [ACL Anthology · 2021.xml](https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2021.acl.xml) | a9660234f8088f63a45acd40b4849b1ed0a19f63fdef7814f6f2d0dd70d2be6c |
| [ACL Anthology · 2025.xml](https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2025.acl.xml) | 2471f9b19050e72d4d2291a2d7409f6c0b87cbc261a07be525101ef55882056d |

```sh
python examples/demo.py --originals originals --out actual-trial
```

同一授权范围内，逐路径保存需要写入 13,175,377 字节。按内容保存的四个对象共 11,046,691 字节，少存 2,128,686 字节，正好等于一份 v1 副本。此处仅比较归档载荷，索引、物化目录和恢复时的工作空间另计。重跑不修改已有副本，仍需读取文件验证内容。

原始论文以明确的修订号建立出版关系。PDF 备份和受限副本是演示新建的管理条目。受限条目按示例计划拒绝，只展示政策分支。另在本地 Debian 非特权用户下独立验证了无读取权限文件与符号链接的处理。没有验证实际机构 ACL、跨租户隔离或云端恢复。

## 局限

仅处理静止、受信任、明确授权的目录，按权限域单独建库。不能在有不可信进程并发替换路径的共享目录运行。原始文件的时间、模式和元数据作为记录保留，恢复只重建内容与父路径。没有凭据管理、自动联网、删除源文件或覆盖冲突项的功能。索引摘要应在可信位置另存，恢复的目录权限须独立设置与检查。

