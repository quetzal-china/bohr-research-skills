# S06 · 期刊合规投稿图导出与技术预检 (`s06-journal-export`)

<p align="left">
  <img src="https://img.shields.io/badge/Python-3.10%2B-55524C?style=flat-square&labelColor=141413" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Offline%20Tests-22%20passed-2B5E4E?style=flat-square&labelColor=141413" alt="22 passed">
  <img src="https://img.shields.io/badge/Pack%20Check-PASS-2B5E4E?style=flat-square&labelColor=141413" alt="Pack Check PASS">
  <img src="https://img.shields.io/badge/Formats-TIFF%20%7C%20PDF%20%7C%20EPS-C85D3E?style=flat-square&labelColor=141413" alt="TIFF PDF EPS">
</p>

> [!TIP]
> **核心亮点（Highlights）**
> - **零改动脚本直出**：在不修改原作者 Matplotlib `make_figure()` 代码的前提下，锁定精确栏宽 `width_mm`（±0.5 mm）与 `max_height_mm`，迭代收敛布局杜绝标签、公式、图例或颜色条裁切。
> - **全格式投稿规范转换**：原生支持 TIFF（`RGB`/`CMYK`/`Grayscale` + `LZW`/无压缩 + 准确 DPI）、PDF 与 EPS（TrueType `fonttype=42` 嵌入或 `TextToPath` 矢量转曲、白底拼合透明度清除 `/CA`/`/ca`/`/SMask`、抬升最小描边线宽并重采样 `imshow` 位图）。
> - **诚实独立文件预检**：`run_preflight()` 直接读取磁盘导出的字节与对象树生成 `preflight.json`，并在负例测试中准确检出低 DPI、Alpha 通道、Type 3 字体、细线与半透明对象（`all_pass: false`）。

根据期刊规范 JSON 与现有 Matplotlib 作图脚本（含 `make_figure()`），自动导出符合投稿系统要求的单页 TIFF / PDF / EPS 图件，并直接读取磁盘上的导出文件生成实测技术预检报告 `preflight.json`。

[详细规范说明 (skill/SKILL.md)](skill/SKILL.md) · [作品与验收说明 (skill/SUBMISSION.md)](skill/SUBMISSION.md)

---

## 快速开始（Quickstart）

```sh
python -X utf8 skill/export_artwork.py <要求.json> <作图脚本.py> <输出目录>
```

输出目录下生成：
- `<file_name>`：符合 `width_mm`、`max_height_mm`、`dpi`、`color_mode`、`compression`、`transparency_allowed`、`fonts`、`min_line_width_pt`、`max_file_size_mb` 等全部要求的投稿图文件；
- `preflight.json`：由独立检验器读取导出文件自身测得的逐项预检报告。

---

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

---

## 本地验证（Verification）

```sh
python -B -m pytest -v -p no:cacheprovider
python -B tools/pack_check.py
```

| 检查项 | 执行命令 | 实测结果 |
|---|---|---|
| 自动化回归与负例诚实度测试 | `python -B -m pytest -p no:cacheprovider -q` | `22 passed`（覆盖 TIFF/PDF/EPS、转曲/嵌入、细线/透明与篡改负例） |
| Skill 打包规范检查 | `python -B tools/pack_check.py` | `PACK_CHECK PASS`（UTF-8 纯文本，零 `cv2` 或外部二进制依赖） |
