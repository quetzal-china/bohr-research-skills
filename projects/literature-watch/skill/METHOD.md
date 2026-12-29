# 回放接口

在 Skill 根目录，Python 3.10+ 标准库。输出为新文件。可将写好的数据交给已有调度器，输入是按历史顺序排列的全部观察窗，无远端写入。

```sh
python watch.py sample.json example.json
python watch.py sample.json second.json --previous example.json
```

自编示例依次为首次发现、重复、修订，outbox 共 2 条草稿。第二次输入完全相同，new_drafts 应为空。按原顺序追加新窗口，旧前缀的快照指纹和订阅必须相同。已有历史修正或规则调整后另存完整回放，先按 event_id 核对旧草稿与已投递回执。不在已发送表里的记录才有资格按实际授权投递。避免把生成草稿当成收件成功。

## 数据

- config.subscription 用稳定的订阅标识。sources 列允许的来源。any_title 是可选的标题词组并集，不填则检查全部。中文为连续字串，拉丁文按词匹配。相关性仍须阅读核实。
- windows 必须连续。start、end、observed_at 均为含时区 ISO 8601。到达时刻落入左闭右开区间。补入一篇旧文时使用本次到达时间并另存原发表时间。没有可用到达时间的记录可以保留为待核。相同时间按普通记录先于更正、稳定键、版本号、内容摘要排序，这是确定性规则，不表示实际先后。
- 每窗 sources 以来源名为键，附 status 和查询证据。ok 表示约定范围内完成。partial 表示可核部分，其他状态保留失败原因。through 是已处理的窗口终点。recheck_from 逐库记录历史最早的不完整区间，须确认已补齐才能提升完整游标。
- items 保留 source、title、observed_at、locator（原响应路径与字段、版本页等），尽量附 first_family、doi、arxiv（含可选 vN）、本库 local_id、作者、期刊、日期及出版关系。至少一项强标识或本库编号。保留附加字段，缺值不推断。正文与摘要里的参考文献 DOI 不能代替本篇编号。
- 题名和首作者姓一致而编号变化时保留 review_publication_link，后续 pending_link_repeat 不增加新文。近似题名、作者换序和更名需另查。经核实可在后续观察里写 resolution 为 distinct 或 linked、附 resolution_evidence。关联时 link_to 指已确认记录的规范 key。不要用构造的关联覆盖原待核记录。输出 review_count 统计历史审查事件，非当前未决总数。
- 有来源的公告可指定 notice 为 correction、withdrawn 或 retracted，附 notice_evidence 与稳定 notice_id。独立公告有不同 DOI 时用 target_doi 指明所指作品。目标未收录时进入待核，核实后追加补录。无稳定公告编号时按证据标识防重。不能只凭标题认定撤稿。

## 查看和恢复

records 逐条对应输入窗口号、行号和动作，outbox 为所有历史草稿，以 subscription 和动作身份生成 event_id。修订保留历史版本号。只有未知版本变为已知时登记 version_resolved。异常时复核原时间、标识冲突及缺失字段。恢复后用原快照重算，检查相同事件 ID 集合。单次回放适合给定的有限题录集合，无法覆盖网络缺失、登录墙或未取得的页面。
