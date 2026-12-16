"""Verify an actual PPTX export against its page plan. Requires Poppler tools."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata
from story import load,save,require


def plain(value):
    return "".join(unicodedata.normalize("NFKC",value).casefold().split())


def verify_text(page,text):
    expected=[*page["fields"].values(),*(v for row in page["table"] for v in row)]
    alltext=plain(text)
    counts=Counter(plain(v) for v in expected)
    missing=[v for v,count in counts.items() if v and alltext.count(v)<count]
    # A matching substring in 184.9 must not satisfy a required standalone 84.9.
    num=r"(?<![\w.])[-+−]?\d+(?:\.\d+)?%?(?!\w)"
    def nums(s):
        return Counter(re.findall(num,unicodedata.normalize("NFKC",s).replace("−","-")))
    deficit=nums("\n".join(expected))-nums(text)
    return {"page":page["number"],"expected_strings":len(expected),
            "missing_strings":missing,"missing_number_counts":dict(deficit)}


def soffice(deck,folder):
    app=shutil.which("libreoffice") or shutil.which("soffice")
    require(app, "LibreOffice unavailable. Supply an actual --pdf export.")
    with tempfile.TemporaryDirectory(dir=folder) as profile:
        subprocess.run([app,"-env:UserInstallation="+Path(profile).resolve().as_uri(),
                        "--headless","--convert-to","pdf","--outdir",str(folder),str(deck)],
                       timeout=100,check=True,capture_output=True)
    pdf=folder/(deck.stem+".pdf")
    require(pdf.exists(),"No PDF exported. Check the Impress component and template first.")
    return pdf


def inspect_export(plan,deck,folder,pdf=None):
    require(sha256(deck.read_bytes()).hexdigest()==plan["pptx_sha256"], "PPTX changed after verification")
    folder.mkdir(exist_ok=False,parents=True)
    if pdf is None:
        pdf=soffice(deck,folder)
    require(shutil.which("pdftotext") and shutil.which("pdftoppm"), "Install Poppler or review manually")
    output=subprocess.run(["pdftotext","-enc","UTF-8","-layout",str(pdf),"-"],capture_output=True,
                          timeout=60,check=True).stdout.decode("utf8")
    pages=output.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    require(len(pages)==len(plan["pages"]), "Export has a different page count")
    checks=[verify_text(p,t) for p,t in zip(plan["pages"],pages,strict=True)]
    subprocess.run(["pdftoppm","-png","-r","96",str(pdf),str(folder/"page")],
                   timeout=90,capture_output=True,check=True)
    images=sorted(folder.glob("page-*.png"))
    require(len(images)==len(pages), "Incomplete preview")
    status="inspect_visually" if not any(r["missing_strings"] or r["missing_number_counts"] for r in checks) else "check_content"
    result=dict(status=status,pages=checks,preview_names=[p.name for p in images],
                pptx_sha256=plan["pptx_sha256"],pdf_sha256=sha256(pdf.read_bytes()).hexdigest())
    save(folder/"review.json",result)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence",type=Path)
    p.add_argument("deck",type=Path)
    p.add_argument("folder",type=Path)
    p.add_argument("--pdf",type=Path)
    a=p.parse_args()
    result=inspect_export(load(a.evidence),a.deck.resolve(),a.folder.resolve(),a.pdf.resolve() if a.pdf else None)
    print(result["status"],len(result["pages"]),"pages")

