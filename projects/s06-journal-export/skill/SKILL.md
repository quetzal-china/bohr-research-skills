---
name: journal-artwork-export
description: 按期刊投稿规范将 Matplotlib 作图脚本导出为合规 TIFF/PDF/EPS 图件，并基于导出文件本身执行独立技术预检生成 preflight.json。
---

# 期刊合规投稿图导出与技术预检

将科研作图脚本（定义 `make_figure()` 并返回 `matplotlib.figure.Figure`）在不改动原脚本的前提下，按期刊 JSON 规范导出为单页合规图件，并直接读取磁盘上的导出文件生成实测预检报告 `preflight.json`。

## CLI 用法

```sh
python -X utf8 export_artwork.py <要求.json> <作图脚本.py> <输出目录>
```

运行后在 `<输出目录>` 下生成：
1. `<file_name>`：按 `要求.json` 中 `file_name` 与 `format`（`TIFF` / `PDF` / `EPS`）导出的单页图件；
2. `preflight.json`：独立读取导出文件量测得到的逐项预检结果与 `all_pass` 汇总布尔值。

仅依赖 Python 标准库与 `matplotlib`、`numpy`、`Pillow`、`PyMuPDF`（`pymupdf`/`fitz`）、`pypdf`，不依赖 Ghostscript、Inkscape 等外部程序。

## 核心合规处理

- **精确栏宽与防裁切排版**：固定画布物理宽度为 `width_mm`（实测误差远小于 ±0.5 mm），尽量保持原图高宽比且不超过 `max_height_mm`。缩小至单栏或双栏时按比例微调字号与间距，并通过 `tight_bbox` 迭代收敛，确保坐标轴标题、数学公式、刻度、图例、颜色条与总标题全部留在图幅内不被裁切。
- **隔离脚本副作用**：强制使用无头 `Agg` 后端；导出时通过 `rc_context` 覆写用户脚本在 import 阶段可能修改的 `savefig.bbox`、`pdf.fonttype`、`ps.fonttype`、`savefig.transparent` 等全局参数。
- **透明度拼合（`transparency_allowed: false`）**：
  - 保留 `facecolor='none'` / `edgecolor='none'` 等真正透明的空描边/空填充语义（不误填白底）；
  - 将所有半透明填充、线条、散点、图例框（含 Matplotlib 默认 `framealpha=0.8`）、文字框、颜色映射表与位图按白底合成公式 $c_{\text{out}} = \alpha c + (1 - \alpha)\cdot 1$ 转为等效不透明颜色；
  - 在 PDF 渲染层拦截清除 `/CA < 1`、`/ca < 1`、`/SMask` 与 `/Group /Transparency`；TIFF 拼合到白底并移除 Alpha 通道。
- **字体处理（PDF / EPS）**：
  - `fonts: "embed"`：强制 `pdf.fonttype = 42` / `ps.fonttype = 42` 嵌入 TrueType 字体（禁止 Type 3 位图字体），保持文本可选中、可检索；
  - `fonts: "outline"`：在矢量渲染层将所有文字与数学公式通过 `TextToPath` 转为无描边填充矢量路径，导出文件零字体定义、零可提取文本，且不产生 0 pt 描边。
- **最小线宽下限（PDF / EPS）**：遍历所有可见描边元素（曲线、网格线、坐标轴脊线、主/次刻度 `markeredgewidth`、误差棒、图例框、柱子边框、等高线、阴影线），并在 PDF/EPS 渲染层兜底，保证每条可见描边线不细于 `min_line_width_pt`（pt），同时保持 `lw=0` 的纯填充区域不额外加边。
- **真实分辨率与嵌入位图 DPI**：
  - TIFF 直接在 `Agg` 画布按目标 `dpi` 原生渲染，正确写入 `XResolution`/`YResolution` 标签，按需转换 `RGB` / `CMYK` / `Grayscale` 与 `LZW` / 无压缩，并检查 `max_file_size_mb`（1 MB = 1024×1024 字节）；
  - PDF / EPS 内含 `imshow` 等位图时，将 `interpolation='none'` 转为等效像素感 `'nearest'` 并开启 `resample=True`，确保嵌入位图有效分辨率不低于要求 `dpi`，同时线条与文字保持纯矢量不栅格化。

## 独立实测预检（`preflight.json`）

预检模块 `run_preflight()` 只读取磁盘上的最终导出文件与规范 JSON，绝不复抄设置：

- **通用项**：`format`（校验真实文件头魔数与单页约束）、`width_mm`（±0.5 mm）、`height_mm`（`<= max_height_mm`）、`file_size_mb`（`<= max_file_size_mb`）。
- **TIFF 专项**：`dpi`（读取 TIFF 分辨率标签与像素尺寸反算物理宽/高）、`color_mode`（`RGB`/`CMYK`/`Grayscale`）、`compression`（要求 LZW 时核查 Tag 259）、`transparency`（`transparency_allowed: false` 时核查无 Alpha 通道）。
- **PDF 专项**：`fonts`（同时以 `pymupdf` 与 `pypdf` 递归核验字体嵌入、零 Type 3、文本可提取或零字体零文本）、`min_line_width_pt`（综合 `get_drawings()` 与 PDF 内容流 `w`/CTM 解析）、`transparency`（递归扫描页面/Form/Image/ExtGState 的 `/ca`、`/CA`、`/SMask`、`/BM`、`/Group`）、`dpi`（检测到嵌入位图时计算最低有效分辨率）。
- **EPS 专项**：纯 Python 解析 DSC 注释（`%%HiResBoundingBox`/`%%BoundingBox`）、`/FontType` 与文本显示算子、图形状态与 `setlinewidth`/`stroke` 最小线宽、透明度扩展算子及 `colorimage`/`image` 有效 DPI。

导出未达标时，对应检查项如实输出 `"pass": false` 且 `"all_pass": false`，CLI 返回非零退出码。
