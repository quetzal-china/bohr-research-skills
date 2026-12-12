# 学术 LaTeX 离线构建与核验

面向玻尔 12 月赛「LaTeX 写作与编译」的 Skill，题号 `product-arena-07-865de7e4`。定位于保留源材料与模板的局部改写、可编辑 TeX 构建、编译错误诊断和 PDF 回读。[本期赛题](https://play.bohrium.com/competition/bohr-product?edition=2026-12) · [官方指南](https://play.bohrium.com/challenge/product-arena-07-865de7e4/guide)

脚本用本地 TeX Live 编译，保留每轮日志和辅助文件指纹。辅助文件稳定后，检查公式、表格及引文编号、PDF 文本和页数，可用 Poppler 生成逐页图像。来源映射和对公式含义的审查保留在案例变更记录中。

## 运行

```sh
export PYTHONDONTWRITEBYTECODE=1
python skill/examples/demo.py demo-output
python -m unittest discover -s tests -v
python tools/pack_check.py --zip skill-local.zip
```

依赖 Python 3.10+、本地 TeX Live 和 Poppler。示例使用 `pdflatex`、内置 `thebibliography`、`article`、`amsmath` 和 Computer Modern；不需联网补包。验证环境为 Debian 中解包的 TeX Live 2025/dev/Debian、pdfTeX 1.40.26、LaTeX2e 2024-11-01 patch 2、Poppler 25.03.0。验证局限于此工具链，其他引擎或需要 BibTeX、Biber 和特定字体的案例须依照原模板测试。

示例以圆环截面积说明公式、两行数据、表格和引文的可复核交付。两次干净编译对比 PDF 字节，回读表格并独立复算面积系数。示例和测试均已在 Debian 的隔离网络命名空间中运行。实际案例使用原始材料、模板和输出契约。[示例原始材料](skill/examples/annulus/SOURCE.md)

平台 CLI 下载公开题包时返回 `datasets: []`，固定案例与平台增益尚未验证。公开仓库地址为计划位置，须在实际发布后核对。脚本契约见 [CONTRACT.md](skill/references/CONTRACT.md)。
