# 期刊合规投稿图导出与技术预检 (`s06-journal-export`)

根据期刊规范 JSON 与现有 Matplotlib 作图脚本（含 `make_figure()`），自动导出符合投稿系统要求的单页 TIFF / PDF / EPS 图件，并直接读取磁盘上的导出文件生成实测技术预检报告 `preflight.json`。

## 快速使用

```sh
python -X utf8 skill/export_artwork.py <要求.json> <作图脚本.py> <输出目录>
```

输出目录下生成：
- `<file_name>`：符合 `width_mm`、`max_height_mm`、`dpi`、`color_mode`、`compression`、`transparency_allowed`、`fonts`、`min_line_width_pt`、`max_file_size_mb` 等全部要求的投稿图文件；
- `preflight.json`：由独立检验器读取导出文件自身测得的逐项预检报告。

## 特性概览

- **精确栏宽与零裁切**：固定成图物理宽度至目标 `width_mm`（±0.5 mm 以内），保持高宽比且不超 `max_height_mm`，自动微调字号与布局防止坐标轴标题、数学公式、图例、颜色条被裁切。
- **TIFF 规范导出**：按目标 `dpi` 在 `Agg` 原生渲染并写入准确分辨率标签；支持 `RGB`、`CMYK`、`Grayscale` 及 `LZW`/无压缩，禁用透明时拼合白底并移除 Alpha 通道。
- **PDF / EPS 矢量规范导出**：
  - `embed`：强制 TrueType（`fonttype=42`）嵌入，杜绝 Type 3 字体，保持文字可选中检索；
  - `outline`：通过 `TextToPath` 将文字与公式转为矢量路径，实现零字体、零文本；
  - `transparency_allowed: false`：白底拼合所有半透明图元（含默认 `framealpha=0.8` 图例框与带掩码位图），清除 PDF `/CA < 1`、`/ca < 1`、`/SMask`、`/Group /Transparency`；
  - `min_line_width_pt`：提升所有可见描边线宽（含坐标轴脊线、主次刻度 `markeredgewidth`、网格线、误差棒、图例框、柱子边框与等高线）；
  - 嵌入位图（`imshow`）自动将 `interpolation='none'` 转为等效 `'nearest'` 并重采样以满足最低有效 `dpi`。
- **零外部二进制依赖**：仅使用 Python 标准库与 `matplotlib`、`numpy`、`Pillow`、`PyMuPDF`、`pypdf`。

## 本地验证

```sh
python -B -m pytest -v -p no:cacheprovider
python -B tools/pack_check.py
```

详细规范说明见 [skill/SKILL.md](skill/SKILL.md)。
