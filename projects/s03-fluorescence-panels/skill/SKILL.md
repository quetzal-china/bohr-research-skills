---
name: fluorescence-microscopy-panels
description: 从多页 16 位 OME-TIFF 或普通 TIFF+JSON 自动生成符合 Nature/Cell 投稿规范的荧光显微多面板组图（统一线性 LUT、色盲安全 Merge、独立精确比例尺、可编辑矢量 SVG/PDF 与 figure_info.json）。
---

# 荧光显微组图与比例尺排版

将显微镜导出的多页 16 位灰度 TIFF 与 `figure.json` 转换为可直接投稿的成品尺寸多面板组图。所有单通道对比度跨样品严格统一，合成图采用色盲友好的蓝/绿/品红/灰白加色映射，每个样品按自身像素尺寸绘制精确比例尺，文字保持 6–8 pt 可编辑矢量文本。

## 快速运行

```sh
python -X utf8 make_figure.py <输入目录> <输出目录>
```

仅依赖 Python 3.9+ 标准库与 `numpy`、`Pillow`、`matplotlib`（禁止引入 `tifffile`、`scikit-image`、`cv2`）。

输出目录内生成：
- `figure.svg`：成品宽度严格等于 `width_cm`，`svg.fonttype = 'none'` 保留可编辑 SVG 文字，嵌入原生无重采样位图。
- `figure.pdf`：TrueType 可编辑文字的矢量 PDF。
- `figure.png`：300 dpi 预览与审校位图。
- `figure_info.json`：按 `figure.json` 样品顺序与按发射波长升序排列的通道顺序记录 `pixel_size_um`、`bit_depth` 以及原始灰度值的 `[display_min, display_max]`。

## 输入与元数据解析

1. **多页 16 位 TIFF 读取**：使用 `PIL.Image.open` 与 `seek(i)` 逐页读取 2D 灰度帧，绝不裁剪、翻转或旋转原图像素。
2. **OME-TIFF 优先解析**：读取 TIFF tag 270（`ImageDescription`）中的 OME-XML（兼容任意 XML 命名空间与 `&#181;` 等字符引用），提取 `Pixels` 的 `PhysicalSizeX`、`PhysicalSizeXUnit`（缺省 `µm`）、`SignificantBits`（缺省 `16`），以及各 `Channel` 的 `Name`、`EmissionWavelength`（nm）；若存在 `TiffData` 的 `FirstC`→`IFD` 映射则按其对应页号。
3. **同名 JSON 回退**：若无有效 OME-XML，则去掉 `.ome`、`.tif`、`.tiff` 后缀（不区分大小写）查找同目录 `.json`，键名全层级大小写不敏感匹配。
4. **单位换算**：像素尺寸支持 `nm`、`µm`、`μm`、`um`，使用十进制精确换算为 `µm` 写入 `pixel_size_um`。

## 通道对齐、LUT、Merge 与比例尺规范

- **跨样品通道对齐与排序**：各样品文件页顺序可不同，按通道 `Name` 精确配对后，统一按 `EmissionWavelength` 升序排列列顺序；通道数 ≥ 2 时最右加 `Merge` 列，仅 1 通道时不生成 `Merge` 列。
- **跨样品统一线性 LUT**：对每一通道汇总全部样品像素，计算共享 `[display_min, display_max]`，严格保证 `display_min <= median(pooled)` 且 `display_max >= p99(pooled)`；所有灰度面板与合成图使用同一线性裁剪映射，无伽马/非线性变换。
- **色盲安全加色 Merge**：按发射波长定色：`< 490 nm` 蓝 `(0, 0, 1)`、`490–560 nm` 绿 `(0, 1, 0)`、`560–640 nm` 品红 `(1, 0, 1)`、`≥ 640 nm` 灰白 `(1, 1, 1)`，各通道线性归一化值直接相加并裁剪到 `[0, 1]`。
- **独立精确比例尺**：每个样品按自身 `pixel_size_um` 在该行最右侧面板内绘制无描边实心矩形比例尺（`linewidth=0`），长度取 `{1, 2, 5} × 10ⁿ` 整数值并占图像宽度的 8%–40%，可见宽度几何误差 < 0.1%（远优于 1% 要求）；标注使用 `µm` 或 `nm`（禁用 `um`）。
- **无拉伸与精确分辨率**：各行按自身原图宽高比排布（误差 < 0.1%），`interpolation='none'` 嵌入原生分辨率位图（确保 `≥ min(原图宽, 300 dpi 成品宽)`），不重叠、不出画布。

## SVG 元素命名（`gid`）

样品序号 `i` 按 `figure.json` 顺序从 1 计数；通道序号 `k` 按发射波长升序从 1 计数：
- 灰度图：`img-<i>-<k>`；合成图：`merge-<i>`（仅 `通道数 >= 2`）
- 通道列标题：`chlabel-<k>`；合成列标题：`chlabel-merge`；样品行标签：`name-<i>`
- 比例尺：`scalebar-<i>`；比例尺标注：`scalelabel-<i>`

## 交付前核对

1. 检查 `figure.svg` 中全部必需 `gid` 存在、无重复，所有 `<text>` 字号严格位于 6–8 pt，且全部位于画布内无重叠。
2. 从 `figure.svg` 解码嵌入 PNG 验证：尺寸无裁剪/翻转/拉伸、灰度与 Merge 像素值与 `figure_info.json` 线性 LUT 逐像素一致。
3. 由 SVG 几何坐标逆算各 `scalebar-<i>` 占所在图像宽度的比例，核验与 `scalelabel-<i>` 数值及 `pixel_size_um` 误差 < 1%。
4. 核对 `figure.pdf` 与 `figure.png`（300 dpi）可正常生成且与 `figure.svg` 一致。
