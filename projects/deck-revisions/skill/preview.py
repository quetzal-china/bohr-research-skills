"""Export a clean PDF preview with an isolated LibreOffice profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import shutil
import subprocess

from revise import scan, digest


def export(deck, out):
    report=scan(deck)
    visible=[r["page"] for r in report["pages"] if not r["hidden"]]
    out.mkdir(parents=True)
    record={"revision":report["parent_sha256"],"status":"partial","visible_pages":visible}
    try:
        office=shutil.which("soffice") or shutil.which("libreoffice")
        if not office:
            raise ValueError("LibreOffice Impress not available")
        with TemporaryDirectory(dir=out) as temp:
            folder=Path(temp).resolve()
            staged=folder/"source.pptx"
            shutil.copyfile(deck,staged)
            if digest(staged.read_bytes())!=report["parent_sha256"]:
                raise ValueError("Deck changed before rendering")
            cmd=[office,"-env:UserInstallation="+(folder/"profile").as_uri(),"--headless",
                 "--convert-to","pdf:impress_pdf_Export","--outdir",str(folder),str(staged)]
            subprocess.run(cmd,check=True,timeout=100,capture_output=True)
            pdf=folder/"source.pdf"
            if not pdf.exists() or not pdf.read_bytes().startswith(b"%PDF-"):
                raise ValueError("Renderer produced no PDF. Confirm Impress support.")
            shutil.copyfile(pdf,out/"preview.pdf")
            record["pdf_sha256"]=digest(pdf.read_bytes())
            if extractor:=shutil.which("pdftotext"):
                text=subprocess.run([extractor,"-enc","UTF-8",str(pdf),"-"],timeout=60,
                                    check=True,capture_output=True).stdout.decode("utf-8")
                pages=text.rstrip("\r\n").removesuffix("\f").split("\f")
                record["pdf_pages"]=len(pages)
                if len(pages)!=len(visible):
                    raise ValueError("PDF page count differs from expected visible slides")
                record["review_text"]=[]
                def key(s):
                    return "".join(s.split()).casefold()
                for page,rendered in zip(visible,pages):
                    for slot in report["pages"][page-1]["slots"]:
                        if "/slide/" in slot["target"] and key(slot["old"]) not in key(rendered):
                            record["review_text"].append(slot["target"])
                record["status"]="review" if record["review_text"] else "text_checked"
            else:
                record["status"]="rendered"
            record["visual_check"]="inspect pages and excluded objects separately"
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        record["reason"]=str(error)
    (out/"preview.json").write_text(json.dumps(record,indent=2,ensure_ascii=False),encoding="utf8")
    return record


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    data=export(args.deck,args.out)
    print(json.dumps(data,ensure_ascii=False))
    if data["status"]=="partial":
        raise SystemExit(2)

