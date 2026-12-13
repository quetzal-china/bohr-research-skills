# 同坐标对照工具 1.0

Python 3.10+ 标准库。脚本路径相对本 Skill 根目录。将确实能成对的读数整理为 UTF-8 CSV。保留原始数据和转换记录。以下为接口示例，自编数字，非正式结果。

~~~csv
group,metric,unit,x,arm,value,source,quality
lot1-channelA,output,mV,1,reference,2.8,A.csv:L3:y,ok
lot1-channelA,output,mV,1,comparison,2.6,B.csv:L3:y,ok
~~~

~~~sh
python -B scripts/contrast.py paired.csv audit.json --limit 0.2
~~~

示例输出摘要为 status=partial，paired_n=1，delta=-0.2，exceeds_limit=false，screen_unavailable=few_pairs。等于容差未超过。示例容差只用于解释接口，实际使用应引用任务或校准文件。输出文件须为新路径。格式、读写或参数错误会返回非零，检查编码、列名和路径后重跑。

- group 写可比较区组键，包含批次、通道、阶段和横轴单位等需要固定的条件。metric、unit 为响应名称和单位。x 是数值坐标或划分号。arm 为 reference 或 comparison，value 为数字，source 为可复核原始文件、行/单元格和字段位置。可选 quality 留空或 ok 表示能读，其余均保留为不可用。饱和与低于检出限请显式标记。
- 同组同指标同单位同 x 每侧恰好一条才配对。不同单位拆开报告，未知单位仅在确认原始量纲可比时做无量纲解释，不换算。不同批次或重复需显式编码，不能任意配对。缺一侧、同侧多条、非数值不插补，列入 unpaired。无效身份见 rejected。以 sha256 固定输入 CSV，csv_end_line 为记录末行；另存原始文件版本。
- trends 统计每侧所有单值有效坐标，paired_trends 仅含共同可用坐标。按数值 x 递增，报告首尾差、升平降步数和严格相邻差换号位置。跨缺口时只是可见点间的净变动。无序标签忽略走势。回线须预先分段；横坐标不一致不自动插值。小数以十进制字符串返回，样本数为整数。
- 每对差 d = comparison − reference。largest_gap_x 保留全部最大绝对差坐标。检查中位偏差和正负数量，整体平移可能没有局部异常。仅单组可选 --limit，判定 |d| 严格大于指定容差。多组有不同限值时分别运行。未指定则 exceeds_limit 为 null。
- 探索性复查用 [NIST 手册修正 Z 规则](https://www.itl.nist.gov/div898/handbook/eda/section3/eda35h.htm)，本工具取 0.67448975 × (d − median(d)) / MAD，MAD 为绝对偏差的中位数，绝对值严格大于 3.5 才列 review_tail。少于五对是本工具保守停算条件，MAD 为零也停算，保留原差。偏态、异方差、相邻相关或有系统走势时先分层和查模型，不能把这个标记解释成显著性、判废或错误原因。
- partial 表示存在排除、单位混合、无组或探索筛查不可用。computed 仅指算完对应读数，不能证明实验通过。另行检查源材料覆盖率、方法与因果解释。
- source 请精确到字段或单元格。同一对两侧的来源字符串相同会暂停该对，待核实；不同写法是否实际同源仍需人工复查。键完整但缺少来源的行同时列入 rejected 和 unpaired，避免漏记重复，不可直接相加统计。数值使用十进制、小数点和可选科学计数，非零量级限 10⁻⁹⁹ 至小于 10¹⁰⁰；默认算术精度 28 位有效数字。
