"""Comprehensive test suite for s06-journal-export (export_artwork.py)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg", force=True)
import matplotlib.pyplot as plt
import numpy as np
import pytest
from PIL import Image
from pypdf import PdfReader

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore[no-redef]

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = PROJECT_ROOT / "skill"
EXPORT_SCRIPT = SKILL_DIR / "export_artwork.py"

sys.path.insert(0, str(SKILL_DIR))
import export_artwork as ea  # noqa: E402


FIG_EXAMPLE_SRC = """\
import numpy as np
import matplotlib.pyplot as plt


def make_figure():
    rng = np.random.default_rng(7)
    cycles = np.arange(1, 201)
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    specs = [('Pristine LiFePO4', 'tab:blue', 162.0, 0.0011),
             ('C-coated LiFePO4', 'tab:red', 158.0, 0.00035)]
    for name, color, q0, k in specs:
        runs = np.array([q0 * np.exp(-k * cycles) + rng.normal(0, 1.2, cycles.size) for _ in range(3)])
        mean, std = runs.mean(0), runs.std(0) + 0.8
        ax.plot(cycles, mean, color=color, lw=1.2, label=name)
        ax.fill_between(cycles, mean - std, mean + std, color=color, alpha=0.2, lw=0)
    ax.set_xlabel('Cycle number')
    ax.set_ylabel('Discharge capacity (mAh g$^{-1}$)')
    ax.set_xlim(0, 200)
    ax.grid(True, lw=0.3, ls='--', color='0.6')
    ax.legend(loc='lower left')
    fig.tight_layout()
    return fig
"""

REQ_EXAMPLE_A = {
    "journal": "Journal of Example Electrochemistry",
    "file_name": "Figure2.tif",
    "format": "TIFF",
    "width_mm": 85,
    "max_height_mm": 230,
    "dpi": 600,
    "color_mode": "RGB",
    "compression": "LZW",
    "transparency_allowed": False,
    "fonts": None,
    "min_line_width_pt": None,
    "max_file_size_mb": 20,
}

REQ_EXAMPLE_B = {
    "journal": "Example Energy Letters",
    "file_name": "Fig2.pdf",
    "format": "PDF",
    "width_mm": 89,
    "max_height_mm": 240,
    "dpi": 300,
    "color_mode": "RGB",
    "compression": None,
    "transparency_allowed": False,
    "fonts": "embed",
    "min_line_width_pt": 0.5,
    "max_file_size_mb": 5,
}

ADVERSARIAL_COMPLEX_SRC = r"""\
import numpy as np
import matplotlib.pyplot as plt

# Deliberately hostile import-time rcParams overrides
plt.rcParams['savefig.bbox'] = 'tight'
plt.rcParams['savefig.dpi'] = 72
plt.rcParams['savefig.transparent'] = True
plt.rcParams['pdf.fonttype'] = 3
plt.rcParams['ps.fonttype'] = 3
plt.rcParams['axes.linewidth'] = 0.25
plt.rcParams['xtick.major.width'] = 0.25
plt.rcParams['xtick.minor.width'] = 0.2
plt.rcParams['ytick.major.width'] = 0.25


def make_figure():
    rng = np.random.default_rng(42)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.6))

    x = np.arange(5)
    y = np.array([12.0, 18.5, 15.2, 22.1, 19.4])
    err = np.array([1.2, 2.0, 1.5, 1.8, 1.1])
    ax1.bar(x, y, yerr=err, color='tab:blue', alpha=0.45, edgecolor='black', linewidth=0.25,
            error_kw={'elinewidth': 0.2, 'capthick': 0.25, 'capsize': 3}, label='Bars')
    ax1.plot(x, y + 2, 'o-', lw=0.3, ms=4, mew=0.2, alpha=0.6, color='tab:orange', label='Trend')
    ax1.minorticks_on()
    ax1.grid(True, which='both', lw=0.2, color='0.7')
    ax1.set_xlabel('Condition')
    ax1.set_ylabel('Response (mV)')
    leg = ax1.legend(loc='upper left', framealpha=0.7)
    leg.get_frame().set_linewidth(0.25)

    gx, gy = np.meshgrid(np.linspace(-2, 2, 30), np.linspace(-2, 2, 30))
    gz = np.exp(-(gx**2 + gy**2))
    ax2.contourf(gx, gy, gz, levels=6, cmap='viridis', alpha=0.5)
    ax2.contour(gx, gy, gz, levels=6, colors='black', linewidths=0.2, alpha=0.7)
    sc_x = rng.normal(0, 0.8, 25)
    sc_y = rng.normal(0, 0.8, 25)
    ax2.scatter(sc_x, sc_y, c=sc_x**2 + sc_y**2, cmap='plasma', alpha=0.55, edgecolors='k', linewidths=0.25)
    ax2.set_xlabel(r'$x$ ($\mu$m)')
    ax2.set_ylabel(r'$y$ ($\mu$m)')
    fig.suptitle('Complex Adversarial Panel')
    fig.tight_layout()
    return fig
"""

HEATMAP_RASTER_SRC = """\
import numpy as np
import matplotlib.pyplot as plt


def make_figure():
    fig, ax = plt.subplots(figsize=(6.0, 4.8))
    data = np.linspace(0, 1, 400).reshape(20, 20)
    data[2:5, 3:6] = np.nan
    im = ax.imshow(data, cmap='magma', interpolation='none', alpha=0.75)
    cbar = fig.colorbar(im, ax=ax, label='Intensity (a.u.)')
    cbar.outline.set_linewidth(0.3)
    ax.set_xlabel('Pixel X')
    ax.set_ylabel('Pixel Y')
    ax.set_title('Low-res Heatmap with Masked NaNs')
    fig.tight_layout()
    return fig
"""

TALL_TWINX_SRC = """\
import numpy as np
import matplotlib.pyplot as plt


def make_figure():
    fig, axes = plt.subplots(3, 1, figsize=(4.0, 13.5))
    x = np.linspace(0, 10, 80)
    for i, ax in enumerate(axes):
        ax.plot(x, np.sin(x + i), color='tab:blue', lw=0.35, label=f'S{i+1}')
        ax.set_ylabel(f'Channel {i+1}')
        ax.grid(True, lw=0.25)
        if i == 0:
            ax2 = ax.twinx()
            ax2.plot(x, np.cos(x) * 10, color='tab:red', ls='--', lw=0.35, label='Aux')
            ax2.set_ylabel('Secondary')
    axes[-1].set_xlabel('Time (s)')
    fig.suptitle('Tall Stacked Panels')
    fig.tight_layout()
    return fig
"""


def _run_cli(req_path: Path, script_path: Path, out_dir: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(EXPORT_SCRIPT), str(req_path), str(script_path), str(out_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=90,
        check=False,
    )


def _write_case(tmp_path: Path, name: str, req: dict, script_src: str) -> tuple[Path, Path, Path]:
    case_dir = tmp_path / name
    case_dir.mkdir(parents=True, exist_ok=True)
    req_p = case_dir / "req.json"
    scr_p = case_dir / "plot.py"
    out_d = case_dir / "out"
    req_p.write_text(json.dumps(req, ensure_ascii=False, indent=2), encoding="utf-8")
    scr_p.write_text(script_src, encoding="utf-8")
    return req_p, scr_p, out_d


def test_official_example_a_tiff_cli(tmp_path: Path) -> None:
    req_p, scr_p, out_d = _write_case(tmp_path, "example_a", REQ_EXAMPLE_A, FIG_EXAMPLE_SRC)
    res = _run_cli(req_p, scr_p, out_d)
    assert res.returncode == 0, res.stderr + res.stdout

    tif_path = out_d / "Figure2.tif"
    pf_path = out_d / "preflight.json"
    assert tif_path.exists() and pf_path.exists()

    pf = json.loads(pf_path.read_text(encoding="utf-8"))
    assert pf["file"] == "Figure2.tif"
    assert pf["all_pass"] is True
    for key in ("format", "dpi", "width_mm", "height_mm", "color_mode", "compression", "transparency", "file_size_mb"):
        assert key in pf["checks"]
        assert pf["checks"][key]["pass"] is True

    # Independent PIL verification
    with Image.open(tif_path) as im:
        assert im.format == "TIFF"
        assert im.mode == "RGB"
        assert getattr(im, "n_frames", 1) == 1
        assert im.tag_v2.get(259) == 5  # LZW
        xdpi, ydpi = im.info["dpi"]
        assert abs(xdpi - 600.0) < 0.5 and abs(ydpi - 600.0) < 0.5
        w_mm = im.width / xdpi * 25.4
        h_mm = im.height / ydpi * 25.4
        assert abs(w_mm - 85.0) <= 0.5
        assert h_mm <= 230.0
        # Verify real native pixel count (around 2008 px wide)
        assert im.width >= 1995


def test_official_example_b_pdf_embed_cli(tmp_path: Path) -> None:
    req_p, scr_p, out_d = _write_case(tmp_path, "example_b", REQ_EXAMPLE_B, FIG_EXAMPLE_SRC)
    res = _run_cli(req_p, scr_p, out_d)
    assert res.returncode == 0, res.stderr + res.stdout

    pdf_path = out_d / "Fig2.pdf"
    pf = json.loads((out_d / "preflight.json").read_text(encoding="utf-8"))
    assert pf["file"] == "Fig2.pdf"
    assert pf["all_pass"] is True
    for key in ("format", "width_mm", "height_mm", "fonts", "min_line_width_pt", "transparency", "file_size_mb"):
        assert key in pf["checks"]
        assert pf["checks"][key]["pass"] is True
    assert pf["checks"]["min_line_width_pt"]["measured"] >= 0.5

    # Independent PyMuPDF & pypdf verification
    doc = pymupdf.open(str(pdf_path))
    assert len(doc) == 1
    page = doc[0]
    assert abs(page.rect.width * 25.4 / 72.0 - 89.0) <= 0.5
    assert page.rect.height * 25.4 / 72.0 <= 240.0
    fonts = page.get_fonts(full=True)
    assert len(fonts) > 0
    assert all(f[2].lower() != "type3" for f in fonts)
    txt = page.get_text("text")
    assert "Cycle number" in txt
    assert "Discharge capacity" in txt
    assert "Pristine LiFePO4" in txt
    lws = [d["width"] for d in page.get_drawings() if d.get("color") is not None and d.get("width")]
    assert lws and min(lws) >= 0.5 - 1e-4
    doc.close()

    # Check zero ExtGState alpha < 1
    reader = PdfReader(str(pdf_path))
    res_dict = reader.pages[0]["/Resources"].get_object()
    if "/ExtGState" in res_dict:
        for _, eref in res_dict["/ExtGState"].get_object().items():
            eobj = eref.get_object()
            for k in ("/ca", "/CA"):
                if k in eobj:
                    assert float(eobj[k]) >= 0.9999


@pytest.mark.parametrize(
    ("color_mode", "compression", "width_mm", "dpi"),
    [
        ("CMYK", "LZW", 85, 600),
        ("Grayscale", None, 174, 300),
    ],
)
def test_tiff_cmyk_and_grayscale(tmp_path: Path, color_mode: str, compression: str | None, width_mm: int, dpi: int) -> None:
    req = {
        "journal": "Test Journal",
        "file_name": f"fig_{color_mode.lower()}.tif",
        "format": "TIFF",
        "width_mm": width_mm,
        "max_height_mm": 230,
        "dpi": dpi,
        "color_mode": color_mode,
        "compression": compression,
        "transparency_allowed": False,
        "fonts": None,
        "min_line_width_pt": None,
        "max_file_size_mb": 20,
    }
    req_p, scr_p, out_d = _write_case(tmp_path, f"tif_{color_mode}", req, FIG_EXAMPLE_SRC)
    art, _, pf = ea.export_artwork(req_p, scr_p, out_d)
    assert pf["all_pass"] is True
    assert pf["checks"]["color_mode"]["measured"] == color_mode
    if compression is None:
        assert "compression" not in pf["checks"]
    else:
        assert pf["checks"]["compression"]["measured"] == compression

    with Image.open(art) as im:
        expected_mode = "L" if color_mode == "Grayscale" else color_mode
        assert im.mode == expected_mode
        xdpi, _ = im.info["dpi"]
        assert abs(xdpi - dpi) < 0.5
        assert abs(im.width / xdpi * 25.4 - width_mm) <= 0.5


def test_pdf_outline_zero_fonts_and_text(tmp_path: Path) -> None:
    req = dict(REQ_EXAMPLE_B)
    req["file_name"] = "Fig2_outline.pdf"
    req["fonts"] = "outline"
    req["min_line_width_pt"] = 0.6

    req_p, scr_p, out_d = _write_case(tmp_path, "pdf_outline", req, FIG_EXAMPLE_SRC)
    art, _, pf = ea.export_artwork(req_p, scr_p, out_d)
    assert pf["all_pass"] is True
    assert pf["checks"]["fonts"]["pass"] is True
    assert pf["checks"]["min_line_width_pt"]["measured"] >= 0.6

    doc = pymupdf.open(str(art))
    page = doc[0]
    assert page.get_fonts(full=True) == []
    assert page.get_text("text").strip() == ""
    assert len(page.get_drawings()) > 20
    doc.close()


@pytest.mark.parametrize("font_mode", ["embed", "outline"])
def test_eps_embed_and_outline_with_fractional_min_lw(tmp_path: Path, font_mode: str) -> None:
    req = {
        "journal": "EPS Test Journal",
        "file_name": f"Fig2_{font_mode}.eps",
        "format": "EPS",
        "width_mm": 89,
        "max_height_mm": 240,
        "dpi": 300,
        "color_mode": None,
        "compression": None,
        "transparency_allowed": False,
        "fonts": font_mode,
        "min_line_width_pt": 0.75,  # Tests EPS marker %.1f rounding trap!
        "max_file_size_mb": 10,
    }
    req_p, scr_p, out_d = _write_case(tmp_path, f"eps_{font_mode}", req, FIG_EXAMPLE_SRC)
    art, _, pf = ea.export_artwork(req_p, scr_p, out_d)
    assert pf["all_pass"] is True
    assert pf["checks"]["format"]["measured"] == "EPS"
    assert abs(pf["checks"]["width_mm"]["measured"] - 89.0) <= 0.5
    assert pf["checks"]["min_line_width_pt"]["measured"] >= 0.75
    assert pf["checks"]["transparency"]["measured"] == "none"

    eps_txt = art.read_bytes().decode("latin-1")
    assert eps_txt.startswith("%!PS-Adobe-")
    if font_mode == "outline":
        assert "/FontType" not in eps_txt
        assert "definefont" not in eps_txt
    else:
        assert "/FontType 42" in eps_txt
        assert "/FontType 3" not in eps_txt


@pytest.mark.parametrize(
    ("fmt", "fonts"),
    [
        ("PDF", "embed"),
        ("PDF", "outline"),
        ("EPS", "embed"),
        ("EPS", "outline"),
        ("TIFF", None),
    ],
)
def test_adversarial_complex_script_all_formats(tmp_path: Path, fmt: str, fonts: str | None) -> None:
    ext = {"PDF": "pdf", "EPS": "eps", "TIFF": "tif"}[fmt]
    req = {
        "journal": "Adversarial Journal",
        "file_name": f"complex_{fmt.lower()}_{fonts or 'none'}.{ext}",
        "format": fmt,
        "width_mm": 170 if fmt != "TIFF" else 85,
        "max_height_mm": 220,
        "dpi": 600 if fmt == "TIFF" else 300,
        "color_mode": "CMYK" if fmt == "TIFF" else None,
        "compression": "LZW" if fmt == "TIFF" else None,
        "transparency_allowed": False,
        "fonts": fonts,
        "min_line_width_pt": 0.5 if fmt in ("PDF", "EPS") else None,
        "max_file_size_mb": 20,
    }
    req_p, scr_p, out_d = _write_case(tmp_path, f"adv_{fmt}_{fonts}", req, ADVERSARIAL_COMPLEX_SRC)
    _, _, pf = ea.export_artwork(req_p, scr_p, out_d)
    assert pf["all_pass"] is True, json.dumps(pf, indent=2)


@pytest.mark.parametrize("fmt", ["PDF", "EPS"])
def test_embedded_raster_bitmap_effective_dpi(tmp_path: Path, fmt: str) -> None:
    req = {
        "journal": "Raster-in-Vector Journal",
        "file_name": f"heatmap.{fmt.lower()}",
        "format": fmt,
        "width_mm": 89,
        "max_height_mm": 220,
        "dpi": 300,
        "color_mode": None,
        "compression": None,
        "transparency_allowed": False,
        "fonts": "embed",
        "min_line_width_pt": 0.5,
        "max_file_size_mb": 10,
    }
    req_p, scr_p, out_d = _write_case(tmp_path, f"heatmap_{fmt}", req, HEATMAP_RASTER_SRC)
    _, _, pf = ea.export_artwork(req_p, scr_p, out_d)
    assert pf["all_pass"] is True, json.dumps(pf, indent=2)
    assert "dpi" in pf["checks"]
    assert pf["checks"]["dpi"]["measured"] >= 300.0
    assert pf["checks"]["dpi"]["pass"] is True
    assert pf["checks"]["transparency"]["pass"] is True


def test_tall_figure_clamped_to_max_height_and_twinx(tmp_path: Path) -> None:
    req = {
        "journal": "Tall Figure Journal",
        "file_name": "tall_panels.pdf",
        "format": "PDF",
        "width_mm": 89,
        "max_height_mm": 180,
        "dpi": 300,
        "color_mode": None,
        "compression": None,
        "transparency_allowed": False,
        "fonts": "embed",
        "min_line_width_pt": 0.5,
        "max_file_size_mb": 10,
    }
    req_p, scr_p, out_d = _write_case(tmp_path, "tall_twinx", req, TALL_TWINX_SRC)
    art, _, pf = ea.export_artwork(req_p, scr_p, out_d)
    assert pf["all_pass"] is True, json.dumps(pf, indent=2)
    assert abs(pf["checks"]["width_mm"]["measured"] - 89.0) <= 0.5
    assert pf["checks"]["height_mm"]["measured"] <= 180.0

    doc = pymupdf.open(str(art))
    txt = doc[0].get_text("text")
    assert "Secondary" in txt
    assert "Channel 1" in txt
    assert "Time (s)" in txt
    doc.close()


def test_preflight_honesty_on_non_compliant_files(tmp_path: Path) -> None:
    # 1. PNG disguised as .tif
    fake_tif = tmp_path / "fake.tif"
    Image.new("RGB", (200, 100), (255, 255, 255)).save(fake_tif, format="PNG")
    pf_fake = ea.run_preflight(fake_tif, REQ_EXAMPLE_A)
    assert pf_fake["checks"]["format"]["pass"] is False
    assert pf_fake["all_pass"] is False

    # 2. RGBA uncompressed low-DPI TIFF when RGB LZW 600dpi no-transparency required
    bad_tif = tmp_path / "bad.tif"
    Image.new("RGBA", (500, 300), (255, 0, 0, 128)).save(bad_tif, format="TIFF", dpi=(150.0, 150.0), compression="raw")
    pf_bad_tif = ea.run_preflight(bad_tif, REQ_EXAMPLE_A)
    assert pf_bad_tif["checks"]["dpi"]["pass"] is False
    assert pf_bad_tif["checks"]["color_mode"]["pass"] is False
    assert pf_bad_tif["checks"]["compression"]["pass"] is False
    assert pf_bad_tif["checks"]["transparency"]["pass"] is False
    assert pf_bad_tif["all_pass"] is False

    # 3. Bad PDF: Type 3 font + 0.2pt hairline + alpha=0.25 + low-DPI image
    bad_pdf = tmp_path / "bad.pdf"
    fig, ax = plt.subplots(figsize=(89 / 25.4, 60 / 25.4))
    ax.plot([0, 1], [0, 1], lw=0.2)
    ax.fill_between([0, 1], [0, 0], [0.5, 0.5], alpha=0.25)
    ax.imshow(np.arange(100).reshape(10, 10), interpolation="none")
    ax.set_xlabel("X")
    with matplotlib.rc_context({"pdf.fonttype": 3}):
        fig.savefig(bad_pdf, format="pdf")
    plt.close(fig)

    pf_bad_pdf = ea.run_preflight(bad_pdf, REQ_EXAMPLE_B)
    assert pf_bad_pdf["checks"]["fonts"]["pass"] is False
    assert pf_bad_pdf["checks"]["min_line_width_pt"]["pass"] is False
    assert pf_bad_pdf["checks"]["transparency"]["pass"] is False
    assert pf_bad_pdf["checks"]["dpi"]["pass"] is False
    assert pf_bad_pdf["all_pass"] is False

    # 4. Embedded-font PDF evaluated against outline requirement
    req_outline = dict(REQ_EXAMPLE_B, fonts="outline")
    pf_wrong_mode = ea.run_preflight(bad_pdf, req_outline)
    assert pf_wrong_mode["checks"]["fonts"]["pass"] is False
    assert pf_wrong_mode["all_pass"] is False

    # 5. Bad EPS: Type 3 font + 0.2pt hairline
    bad_eps = tmp_path / "bad.eps"
    fig2, ax2 = plt.subplots(figsize=(89 / 25.4, 60 / 25.4))
    ax2.plot([0, 1], [0, 1], lw=0.2)
    ax2.set_xlabel("X")
    with matplotlib.rc_context({"ps.fonttype": 3}):
        fig2.savefig(bad_eps, format="eps")
    plt.close(fig2)

    req_eps = dict(REQ_EXAMPLE_B, format="EPS", file_name="bad.eps")
    pf_bad_eps = ea.run_preflight(bad_eps, req_eps)
    assert pf_bad_eps["checks"]["fonts"]["pass"] is False
    assert pf_bad_eps["checks"]["min_line_width_pt"]["pass"] is False
    assert pf_bad_eps["all_pass"] is False


EXTERNAL_LEGEND_PCOLORMESH_SRC = r"""\
import numpy as np
import matplotlib.pyplot as plt


def make_figure():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.8))
    x = np.linspace(0, 10, 60)
    for idx, name in enumerate([
        'Control Baseline Series A',
        'High Temperature Annealed B',
        'Surface Passivated Sample C',
        'Composite Core-Shell D',
    ]):
        ax1.plot(x, np.sin(x + idx * 0.6) + idx * 0.4, lw=0.3, alpha=0.65, label=name)
    ax1.set_xlabel('Reaction time (min)')
    ax1.set_ylabel(r'Normalized signal ($\Delta I / I_0$)')
    ax1.grid(True, lw=0.25, alpha=0.5)
    ax1.legend(loc='upper center', bbox_to_anchor=(0.5, -0.22), ncol=4, fontsize=9, framealpha=0.75)

    gx, gy = np.meshgrid(np.linspace(0, 1, 25), np.linspace(0, 1, 25))
    gz = np.sin(3 * gx) * np.cos(3 * gy)
    mesh = ax2.pcolormesh(gx, gy, gz, cmap='coolwarm', shading='auto', alpha=0.8)
    cbar = fig.colorbar(mesh, ax=ax2, fraction=0.04, pad=0.04, label='Phase (rad)')
    cbar.outline.set_linewidth(0.25)
    ax2.set_xlabel('Position X (mm)')
    ax2.set_ylabel('Position Y (mm)')
    fig.suptitle('Wide Multi-Column External Legend and Pcolormesh with Narrow Colorbar')
    fig.tight_layout()
    return fig
"""


@pytest.mark.parametrize(
    ("fmt", "fonts"),
    [
        ("PDF", "embed"),
        ("PDF", "outline"),
        ("EPS", "embed"),
        ("EPS", "outline"),
        ("TIFF", None),
    ],
)
def test_external_multicolumn_legend_and_pcolormesh_single_column(
    tmp_path: Path, fmt: str, fonts: str | None
) -> None:
    ext = {"PDF": "pdf", "EPS": "eps", "TIFF": "tif"}[fmt]
    req = {
        "journal": "Single-Column Stress Journal",
        "file_name": f"ext_leg_{fmt.lower()}_{fonts or 'none'}.{ext}",
        "format": fmt,
        "width_mm": 85,
        "max_height_mm": 220,
        "dpi": 600 if fmt == "TIFF" else 300,
        "color_mode": "RGB" if fmt == "TIFF" else None,
        "compression": "LZW" if fmt == "TIFF" else None,
        "transparency_allowed": False,
        "fonts": fonts,
        "min_line_width_pt": 0.5 if fmt in ("PDF", "EPS") else None,
        "max_file_size_mb": 15,
    }
    req_p, scr_p, out_d = _write_case(tmp_path, f"extleg_{fmt}_{fonts}", req, EXTERNAL_LEGEND_PCOLORMESH_SRC)
    art, _, pf = ea.export_artwork(req_p, scr_p, out_d)
    assert pf["all_pass"] is True, json.dumps(pf, indent=2)
    assert abs(pf["checks"]["width_mm"]["measured"] - 85.0) <= 0.5
    assert pf["checks"]["height_mm"]["measured"] <= 220.0
    if fmt == "PDF" and fonts == "embed":
        doc = pymupdf.open(str(art))
        txt = doc[0].get_text("text")
        assert "Reaction time" in txt
        assert "Control Baseline" in txt
        doc.close()
    elif fmt == "PDF" and fonts == "outline":
        doc = pymupdf.open(str(art))
        assert doc[0].get_fonts(full=True) == []
        assert doc[0].get_text("text").strip() == ""
        doc.close()


def test_eps_large_bitmap_ps3_compression_fallback(tmp_path: Path) -> None:
    """High-DPI heatmap in EPS exceeding tight max_file_size_mb triggers PS3 Flate/ASCII85 compression."""
    req = {
        "journal": "Compact EPS Journal",
        "file_name": "compact_heatmap.eps",
        "format": "EPS",
        "width_mm": 170,
        "max_height_mm": 220,
        "dpi": 300,
        "color_mode": None,
        "compression": None,
        "transparency_allowed": False,
        "fonts": "embed",
        "min_line_width_pt": 0.5,
        "max_file_size_mb": 1.0,
    }
    req_p, scr_p, out_d = _write_case(tmp_path, "eps_compact", req, HEATMAP_RASTER_SRC)
    art, _, pf = ea.export_artwork(req_p, scr_p, out_d)
    assert pf["all_pass"] is True, json.dumps(pf, indent=2)
    assert pf["checks"]["file_size_mb"]["measured"] <= 1.0
    assert pf["checks"]["dpi"]["measured"] >= 300.0
    eps_txt = art.read_bytes().decode("latin-1")
    assert "/FlateDecode filter" in eps_txt
