# 期刊合规投稿图导出与技术预检

## 好任务

科研作图脚本通常按屏幕预览尺寸编写，直接导出投稿极易在期刊技术预检（artwork check）阶段被退稿：单栏缩放后标签被裁切、宽度偏离栏宽、TIFF 缺真实 DPI 或含透明通道/错色彩模式、PDF 嵌入 Type 3 字体或未按要求文字转曲、网格/刻度/误差棒细于 0.5 pt、半透明置信带或默认半透明图例框引入透明度对象、以及 `imshow` 嵌入位图有效分辨率不足。本任务要求在不修改原作者作图脚本的前提下，实现跨 TIFF/PDF/EPS 的合规导出与独立文件实测预检。

## 好作品

`export_artwork.py` 提供单一 CLI 入口：

```sh
python -X utf8 export_artwork.py <要求.json> <作图脚本.py> <输出目录>
```

核心设计采用“图元层规范化 + 矢量渲染层拦截 + 独立文件实测预检”三层架构：
- **精确尺寸与防裁切排版**：锁定 `width_mm` 与 `max_height_mm`，按缩放比调整字号并迭代收敛 `tight_bbox`，杜绝 `bbox_inches='tight'` 导致的宽度漂移与标签裁切。
- **全要素合规转换**：白底透明度拼合（覆盖填充、曲线、散点、图例框、`imshow`/颜色条与 PDF `/CA`/`/ca`/`/SMask`）、TrueType 字体嵌入（`fonttype=42`）与 `TextToPath` 矢量转曲、全图元最小描边线宽抬升（含主次刻度 `markeredgewidth` 与 EPS 标记线宽舍入保护）、以及原生高 DPI TIFF（RGB/CMYK/Grayscale + LZW）与高有效 DPI 嵌入位图导出。
- **诚实独立预检**：`run_preflight()` 直接读取磁盘导出的 TIFF/PDF/EPS 字节与对象树，通过 Pillow、PyMuPDF、pypdf 及纯 Python PostScript 解析器实测每项指标并写出 `preflight.json`，未达标时如实报错。

## 好效果

配套测试套件 `tests/test_s06.py` 覆盖单栏/双栏 TIFF（RGB/CMYK/Grayscale、LZW/无压缩）、PDF（字体嵌入与全文字转曲）、EPS（字体嵌入与全文字转曲）、半透明置信带/散点/热图/图例、超细网格/刻度/误差棒/等高线、`interpolation='none'` 嵌入位图有效 DPI、超长高宽比裁限与负例诚实度验证（篡改格式、低 DPI、Alpha 通道、Type 3 字体、细线、半透明 PDF 等均准确检出 `all_pass: false`）。仅依赖沙箱预装 Python 科学库，零外部二进制依赖。
