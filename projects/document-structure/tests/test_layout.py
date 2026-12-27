from collections import Counter
from pathlib import Path
import json
import subprocess
import sys

import pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skill"))
sys.path.insert(0,str(ROOT/"examples"))
from layout import from_poppler, order, role_for, transcript
from demo import evaluate


def block(i,side,y,role="text",w=200):
    x={"L":60,"R":326,"F":60}[side]
    return dict(id=i,box=[x,y,x+w,y+70],weight=110,role=role)


def page():
    return [block(1,"L",100),block(2,"R",100),block(3,"L",190),block(4,"R",190)]


def test_interleaved():
    assert order(page(),600,800)["reading_order"]==[1,3,2,4]


def test_undisturbed():
    seq=page()
    out=order([seq[i] for i in (0,2,1,3)],600,800)
    assert out["moved"]==0 and out["method"]=="two_columns_native"


def test_margin_separate():
    blocks=page()+[block(5,"L",720,"folio")]
    out=order(blocks,600,800)
    assert out["margins"]==[5] and 5 not in out["reading_order"]


def test_centered_folio_and_nonfolio():
    assert role_for("2038",[285,770,310,785],12,False,600,800,12,1)=="folio"
    assert role_for("2038",[40,770,60,785],12,False,600,800,12,1)!="folio"
    assert role_for("Input",[60,18,99,26],7,False,600,800,12,1)=="text"


def test_ambiguous_dense_table():
    grid=[dict(id=i+10,weight=0,box=[x,50,x+30,60],role="text") for i,x in enumerate([70,220,340,455])]
    out=order(page()+grid,600,800)
    assert out["method"]=="native_uncertain" and "wide_table_candidate" in out["review"]
    assert out["moved"]==0


def test_overlapping_spanner():
    assert order(page()+[block("cap","F",130,"caption",440)],600,800)["method"]=="native_uncertain"


def test_horizontal_bands():
    data=page()+[block(5,"F",280,"caption",460)]
    for i,row in enumerate(page()):
        data.append(block(6+i,"RL"[i%2],400+90*(i//2)))
    assert order(data,600,800)["reading_order"]==[1,3,2,4,5,7,9,6,8]


def test_sparse_short_lines():
    rows=page()
    for row in rows:row["weight"]=3
    assert order(rows,600,800)["reading_order"]==[1,2,3,4]


def test_single_column():
    a=[block(1,"F",120,w=450),block(2,"F",240,w=420)]
    assert order(a,600,800)["method"]=="native"


def test_no_text():
    r=from_poppler(b'<doc><page width="612" height="792"></page></doc>')
    assert r["status"]=="partial" and "no_readable_body" in r["pages"][0]["review"]


def test_unicode_and_locator():
    raw='''<doc><page width="602" height="800"><flow>
    <block xMin="10" yMin="20" xMax="180" yMax="40">
    <line xMin="10" yMin="20" xMax="180" yMax="40">
    <word xMin="10" yMin="20" xMax="30" yMax="40">θ²</word>
    <word xMin="40" yMin="20" xMax="80" yMax="40">≤\x01</word>
    </line></block></flow></page></doc>'''.encode("utf8")
    r=from_poppler(raw)
    line=r["pages"][0]["blocks"][0]["lines"][0]
    assert line["text"]=="θ² ≤�" and line["words"][0]["bbox"]==[10,20,30,40]
    assert line["id"]=="p1.b0.l1"
    assert r["replaced_control_bytes"]==[[raw.index(b"\x01"),1]]
    assert "θ² ≤�" in list(transcript(r))


def test_invalid_dump():
    with pytest.raises(ValueError):
        from_poppler(b"<doc/>")


def test_overwrite_guard(tmp_path):
    src=tmp_path/"bad.pdf"
    src.write_text("sample")
    bad=tmp_path/"old.json"
    bad.write_text("existing")
    out=subprocess.run([sys.executable,ROOT/"skill/layout.py",src,bad],capture_output=True)
    assert out.returncode!=0 and bad.read_text()=="existing"


def test_retained_geometry():
    data=json.loads((ROOT/"examples/geometry.json").read_text(encoding="utf8"))
    for key,record in data.items():
        results,_=evaluate(record["pages"])
        assert results.get("losses",0)==0
        if key=="squad":
            assert results["raw"]==2 and results["reordered"]==0
        if key=="attention":
            assert results.get("pages_scored",0)==0


@pytest.mark.parametrize("name,role",[("Abstract","section"),("Table 1: Metrics","caption"),
                                    ("Figure 2. Left","caption"),("(15a)","equation_number_candidate")])
def test_role_hint(name,role):
    assert role_for(name,[23,125,54,142],10,False,600,800,11,2)==role



@pytest.mark.parametrize("field,expected",[
    ("no",None),
    ("yes (print:yes copy:yes change:no)",None),
    ("yes (print:yes copy:no change:yes)","restricted"),
    ("yes","restricted"),
    ("","unverified_permissions"),
])
def test_copy_permission(field,expected,monkeypatch,tmp_path):
    import layout
    info=subprocess.CompletedProcess(["pdfinfo"],0,("Encrypted: "+field).encode(),b"")
    assert layout.preflight(info)==expected
    if expected:
        monkeypatch.setattr(layout.shutil,"which",lambda x:x)
        def inspect(cmd, **kwargs):
            assert cmd[0]=="pdfinfo"
            return info
        monkeypatch.setattr(layout.subprocess,"run",inspect)
        assert layout.extract(tmp_path/"x.pdf")["status"]==expected


def test_structured_outline_hierarchy_and_references():
    from layout import build_structured

    report = {
        "filename": "paper.pdf",
        "reader": "test",
        "status": "text_extracted",
        "page_count": 2,
        "pages": [
            {
                "page": 1,
                "width": 600,
                "height": 800,
                "method": "native",
                "reading_order": ["p1.b0", "p1.b1", "p1.b2", "p1.b3", "p1.b4", "p1.b5", "p1.b6"],
                "margins": [],
                "review": [],
                "blocks": [
                    {"id": "p1.b0", "role": "title_candidate", "box": [70, 50, 520, 80], "weight": 20, "lines": [{"id": "p1.b0.l1", "box": [70, 50, 520, 80], "text": "Structured Parsing Study"}]},
                    {"id": "p1.b1", "role": "byline_candidate", "box": [120, 90, 480, 110], "weight": 15, "lines": [{"id": "p1.b1.l1", "box": [120, 90, 480, 110], "text": "Alice Smith, Bob Lee"}]},
                    {"id": "p1.b2", "role": "section", "box": [70, 140, 160, 155], "weight": 8, "lines": [{"id": "p1.b2.l1", "box": [70, 140, 160, 155], "text": "Abstract"}]},
                    {"id": "p1.b3", "role": "text", "box": [70, 165, 520, 210], "weight": 60, "lines": [
                        {"id": "p1.b3.l1", "box": [70, 165, 520, 185], "text": "We propose an architecture for multi-"},
                        {"id": "p1.b3.l2", "box": [70, 188, 520, 210], "text": "column parsing and self-"},
                        {"id": "p1.b3.l3", "box": [70, 212, 520, 232], "text": "attention evaluation as shown in Figure 1 and Table 9."},
                    ]},
                    {"id": "p1.b4", "role": "section", "box": [70, 260, 240, 276], "weight": 12, "lines": [{"id": "p1.b4.l1", "box": [70, 260, 240, 276], "text": "1 Introduction"}]},
                    {"id": "p1.b5", "role": "section", "box": [70, 300, 260, 316], "weight": 12, "lines": [{"id": "p1.b5.l1", "box": [70, 300, 260, 316], "text": "1.1 Problem Scope"}]},
                    {"id": "p1.b6", "role": "text", "box": [70, 325, 520, 360], "weight": 45, "lines": [
                        {"id": "p1.b6.l1", "box": [70, 325, 520, 342], "text": "Our algorithmic pipeline handles evalua-"},
                        {"id": "p1.b6.l2", "box": [70, 344, 520, 360], "text": "tion benchmarks reliably."},
                    ]},
                ],
            },
            {
                "page": 2,
                "width": 600,
                "height": 800,
                "method": "native",
                "reading_order": ["p2.b0", "p2.b1", "p2.b2", "p2.b3", "p2.b4", "p2.b5"],
                "margins": [],
                "review": [],
                "blocks": [
                    {"id": "p2.b0", "role": "caption", "box": [70, 80, 480, 100], "weight": 20, "lines": [{"id": "p2.b0.l1", "box": [70, 80, 480, 100], "text": "Figure 1: Pipeline overview."}]},
                    {"id": "p2.b1", "role": "section", "box": [70, 140, 220, 156], "weight": 15, "lines": [{"id": "p2.b1.l1", "box": [70, 140, 220, 156], "text": "Acknowledgments"}]},
                    {"id": "p2.b2", "role": "text", "box": [70, 165, 480, 185], "weight": 25, "lines": [{"id": "p2.b2.l1", "box": [70, 165, 480, 185], "text": "We thank the reviewers."}]},
                    {"id": "p2.b3", "role": "section", "box": [70, 210, 200, 226], "weight": 10, "lines": [{"id": "p2.b3.l1", "box": [70, 210, 200, 226], "text": "References"}]},
                    {"id": "p2.b4", "role": "text", "box": [70, 235, 520, 280], "weight": 60, "lines": [
                        {"id": "p2.b4.l1", "box": [70, 235, 520, 255], "text": "[1] A. Author. First paper. 2024."},
                        {"id": "p2.b4.l2", "box": [70, 260, 520, 280], "text": "[2] B. Author. Second paper. 2025."},
                    ]},
                    {"id": "p2.b5", "role": "footnote_candidate", "box": [70, 720, 400, 738], "weight": 20, "lines": [{"id": "p2.b5.l1", "box": [70, 720, 400, 738], "text": "1 Equal contribution."}]},
                ],
            },
        ],
    }

    s = build_structured(report)
    kinds = [(x["kind"], x["level"], x["number"], x["parent_id"]) for x in s["outline"]]
    assert kinds[0] == ("title", 0, None, None)
    assert kinds[1] == ("byline", 0, None, None)
    assert kinds[2] == ("abstract", 1, None, None)
    sec1 = next(x for x in s["outline"] if x["number"] == "1")
    sec11 = next(x for x in s["outline"] if x["number"] == "1.1")
    assert sec11["parent_id"] == sec1["id"]
    assert sec11["block_ids"] == ["p1.b6", "p2.b0"]
    assert s["references"]["entry_count_estimate"] == 2
    assert len(s["footnotes"]) == 1 and s["footnotes"][0]["marker"] == "1"
    # Dehyphenation suggestions keep raw text untouched and classify compounds
    dehy = {d["suggested"]: d["confidence"] for d in s["dehyphenation_suggestions"]}
    assert dehy["evaluation"] == "high"
    assert dehy["selfattention"] == "review_compound"
    assert report["pages"][0]["blocks"][6]["lines"][0]["text"].endswith("evalua-")
    # Cross-reference completeness catches missing Table 9 caption while Figure 1 is present
    assert s["cross_references"]["referenced_but_missing_captions"] == ["Table 9"]
    assert s["self_check"]["reading_order_blocks_preserved"] is True


def test_equation_and_math_span_index():
    from layout import build_structured

    report = {
        "filename": "math.pdf",
        "reader": "2.3",
        "status": "partial",
        "page_count": 1,
        "pages": [
            {
                "page": 1,
                "width": 600,
                "height": 800,
                "method": "native",
                "reading_order": ["p1.b0", "p1.b1", "p1.b2"],
                "margins": [],
                "review": [],
                "blocks": [
                    {
                        "id": "p1.b0",
                        "role": "text",
                        "box": [140, 200, 420, 225],
                        "weight": 5,
                        "lines": [
                            {
                                "id": "p1.b0.l1",
                                "box": [140, 200, 420, 225],
                                "text": "α − β ≤ γ2",
                                "spans": [
                                    {"text": "α − β ≤ γ", "bbox": [140, 200, 390, 220], "font": "CMMI10", "size": 11.0, "flags": 0, "origin": [140, 215]},
                                    {"text": "2", "bbox": [392, 198, 402, 210], "font": "CMR7", "size": 7.0, "flags": 0, "origin": [392, 208]},
                                ],
                            }
                        ],
                    },
                    {
                        "id": "p1.b1",
                        "role": "equation_number_candidate",
                        "box": [500, 202, 540, 222],
                        "weight": 1,
                        "lines": [{"id": "p1.b1.l1", "box": [500, 202, 540, 222], "text": "(15a)", "spans": []}],
                    },
                    {
                        "id": "p1.b2",
                        "role": "text",
                        "box": [80, 300, 420, 320],
                        "weight": 10,
                        "lines": [
                            {
                                "id": "p1.b2.l1",
                                "box": [80, 300, 420, 320],
                                "text": "a \ue001 b",
                                "spans": [{"text": "a \ue001 b", "bbox": [80, 300, 200, 320], "font": "Symbol", "size": 10.0, "flags": 0, "origin": [80, 315]}],
                            }
                        ],
                    },
                ],
            }
        ],
    }

    s = build_structured(report)
    eq15 = next(e for e in s["equations"] if e["equation_number"] == "(15a)")
    assert eq15["kind"] == "display_equation"
    assert eq15["block_id"] == "p1.b0"
    assert eq15["number_block_id"] == "p1.b1"
    assert "CMMI10" in eq15["math_fonts"]
    assert "sub_superscript_geometry" in eq15["cues"]
    assert "unicode_minus" in eq15["cues"]
    assert eq15["needs_visual_check"] is True
    sym_eq = next(e for e in s["equations"] if e["block_id"] == "p1.b2")
    assert "symbol_font_encoding" in sym_eq["visual_check_reasons"]
    assert "pua_glyph" in sym_eq["visual_check_reasons"]
    assert any(w["kind"] == "pua_glyph" for w in s["self_check"]["glyph_warnings"])
    assert 1 in s["self_check"]["flagged_pages"]


def test_caption_only_continued_table_poppler():
    raw = """<doc>
    <page width="600" height="800"><flow>
      <block xMin="60" yMin="100" xMax="500" yMax="116"><line xMin="60" yMin="100" xMax="500" yMax="116">
        <word xMin="60" yMin="100" xMax="100" yMax="116">Table</word>
        <word xMin="105" yMin="100" xMax="120" yMax="116">2:</word>
        <word xMin="125" yMin="100" xMax="220" yMax="116">Results</word>
      </line></block>
    </flow></page>
    <page width="600" height="800"><flow>
      <block xMin="60" yMin="90" xMax="500" yMax="106"><line xMin="60" yMin="90" xMax="500" yMax="106">
        <word xMin="60" yMin="90" xMax="100" yMax="106">Table</word>
        <word xMin="105" yMin="90" xMax="115" yMax="106">2</word>
        <word xMin="120" yMin="90" xMax="210" yMax="106">(continued)</word>
      </line></block>
    </flow></page>
    </doc>""".encode("utf8")
    r = from_poppler(raw)
    s = r["structure"]
    assert len(s["continued_table_groups"]) == 1
    assert s["continued_table_groups"][0]["pages"] == [1, 2]
    assert s["continued_table_groups"][0]["source"] == "caption_only"
    assert len(s["self_check"]["unextracted_tables"]) == 2


def test_pymupdf_end_to_end_tables_continued_scanned_and_cli(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")

    pdf_path = tmp_path / "synthetic_paper.pdf"
    doc = pymupdf.open()

    # Page 1: Title, section, merged-cell Table 1
    p1 = doc.new_page(width=600, height=800)
    p1.insert_text((70, 80), "Neural Document Structure Benchmark", fontsize=18)
    p1.insert_text((70, 120), "Abstract", fontsize=11)
    p1.insert_text((70, 145), "We evaluate Table 1 and Table 2 across pages.", fontsize=10)
    p1.insert_text((50, 200), "Table 1: Merged header and row spans.", fontsize=10)
    s1 = p1.new_shape()
    s1.draw_rect((50, 220, 410, 310))
    s1.draw_line((50, 250), (410, 250))
    s1.draw_line((170, 280), (410, 280))
    s1.draw_line((170, 220), (170, 310))
    s1.draw_line((290, 250), (290, 310))
    s1.finish(color=(0, 0, 0), width=1)
    s1.commit()
    p1.insert_text((70, 240), "Dataset")
    p1.insert_text((240, 240), "Accuracy (%)")
    p1.insert_text((70, 285), "SQuAD")
    p1.insert_text((190, 270), "Dev 88.5")
    p1.insert_text((310, 270), "Test 89.1")
    p1.insert_text((190, 300), "Dev 90.2")
    p1.insert_text((310, 300), "Test 91.0")

    # Bottom of page 1: start of Table 2
    p1.insert_text((50, 560), "Table 2: Long experiment log.", fontsize=10)
    s2 = p1.new_shape()
    s2.draw_rect((50, 580, 410, 670))
    s2.draw_line((50, 610), (410, 610))
    s2.draw_line((50, 640), (410, 640))
    s2.draw_line((170, 580), (170, 670))
    s2.draw_line((290, 580), (290, 670))
    s2.finish(color=(0, 0, 0), width=1)
    s2.commit()
    p1.insert_text((70, 600), "Run", fontsize=10)
    p1.insert_text((190, 600), "Loss", fontsize=10)
    p1.insert_text((310, 600), "Acc", fontsize=10)
    p1.insert_text((70, 630), "r1", fontsize=10)
    p1.insert_text((190, 630), "0.31", fontsize=10)
    p1.insert_text((310, 630), "0.89", fontsize=10)
    p1.insert_text((70, 660), "r2", fontsize=10)
    p1.insert_text((190, 660), "0.28", fontsize=10)
    p1.insert_text((310, 660), "0.91", fontsize=10)

    # Page 2: Continued Table 2 with repeated header
    p2 = doc.new_page(width=600, height=800)
    p2.insert_text((50, 75), "Table 2 (continued)", fontsize=10)
    s3 = p2.new_shape()
    s3.draw_rect((50, 95, 410, 155))
    s3.draw_line((50, 125), (410, 125))
    s3.draw_line((170, 95), (170, 155))
    s3.draw_line((290, 95), (290, 155))
    s3.finish(color=(0, 0, 0), width=1)
    s3.commit()
    p2.insert_text((70, 115), "Run", fontsize=10)
    p2.insert_text((190, 115), "Loss", fontsize=10)
    p2.insert_text((310, 115), "Acc", fontsize=10)
    p2.insert_text((70, 145), "r3", fontsize=10)
    p2.insert_text((190, 145), "0.24", fontsize=10)
    p2.insert_text((310, 145), "0.93", fontsize=10)

    # Page 3: Scanned image-only page (zero text + large full-page bitmap)
    p3 = doc.new_page(width=600, height=800)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 140), False)
    pix.clear_with(240)
    p3.insert_image(pymupdf.Rect(20, 20, 580, 780), pixmap=pix)
    doc.save(pdf_path)
    doc.close()

    out_json = tmp_path / "blocks.json"
    out_txt = tmp_path / "reading.txt"
    out_struct = tmp_path / "structure.json"
    renders = tmp_path / "renders"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "skill/layout.py"),
            "--engine",
            "pymupdf",
            str(pdf_path),
            str(out_json),
            "--text",
            str(out_txt),
            "--structured",
            str(out_struct),
            "--render-flagged",
            str(renders),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    struct = json.loads(out_struct.read_text(encoding="utf8"))

    # Verify merged cells in Table 1
    t1 = next(t for t in struct["tables"] if t["caption_label"] == "Table 1")
    assert t1["merged_cells_count"] == 2
    assert any(c["colspan"] == 2 for c in t1["cells"])
    assert any(c["rowspan"] == 2 for c in t1["cells"])
    assert "| Dataset |" in t1["markdown"]

    # Verify cross-page continued Table 2
    t2_p1 = next(t for t in struct["tables"] if t["page"] == 1 and t["caption_label"] == "Table 2")
    t2_p2 = next(t for t in struct["tables"] if t["page"] == 2)
    assert t2_p2["continuation_of"] == t2_p1["id"]
    assert t2_p2["repeated_header"] is True
    assert len(struct["continued_table_groups"]) == 1
    assert struct["continued_table_groups"][0]["pages"] == [1, 2]

    # Verify scanned page detection and flagged page rendering
    assert struct["self_check"]["scanned_pages"] == [3]
    assert 3 in struct["self_check"]["flagged_pages"]
    assert (renders / "page_003.png").exists()

    # Overwrite guard on --structured
    proc2 = subprocess.run(
        [
            sys.executable,
            str(ROOT / "skill/layout.py"),
            "--engine",
            "pymupdf",
            str(pdf_path),
            str(tmp_path / "blocks2.json"),
            "--structured",
            str(out_struct),
        ],
        capture_output=True,
        text=True,
    )
    assert proc2.returncode != 0


def test_pymupdf_encrypted_restricted_pdf(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    from layout import extract

    enc_path = tmp_path / "locked.pdf"
    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((72, 72), "Secret content")
    doc.save(
        enc_path,
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner123",
        user_pw="user123",
        permissions=0,
    )
    doc.close()
    res = extract(enc_path, engine="pymupdf")
    assert res["status"] == "restricted"
    assert res["pages"] == []

