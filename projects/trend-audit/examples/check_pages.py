"""Independent check against rendered ACL volume pages, without the XML parser or timeline."""
import json
import re
import sys
from html import unescape
from pathlib import Path
from unicodedata import normalize


def parse(html, year):
    assert "</html>" in html.lower(), "Incomplete page"
    def plain(t):
        return " ".join(normalize('NFKC', unescape(re.sub('<[^>]+>', '', t))).casefold().split())
    titles = re.findall(rf'<strong><a [^>]*href=/{year}\.acl-long\.(\d+)/>(.*?)</a>',html,re.S)
    abstracts = dict(re.findall(rf'id=abstract-{year}--acl-long--(\d+)><div [^>]*>(.*?)</div>',html,re.S))
    full = re.compile(r'(?<![a-z0-9_])large language models?(?![a-z0-9_])')
    acronym = re.compile(r'(?<![a-z0-9_])llms?(?![a-z0-9_])')
    result = {}
    for pid, source in titles:
        if pid == '0':  # volume front matter
            continue
        title = plain(source)
        abstract = plain(abstracts.get(pid,''))
        assert int(pid) not in result
        result[int(pid)] = sum(2**i for i,flag in enumerate([
            full.search(title),acronym.search(title),full.search(abstract),acronym.search(abstract),not abstract
        ]) if flag)
    return result


def main(folder):
    features=json.loads(Path(__file__).with_name("presence.json").read_text(encoding="utf8"))["features"]
    bad=0
    for year, expected in features.items():
        observed=parse((folder/f"{year}.html").read_text(encoding="utf8"),year)
        want=dict(expected)
        diff=[(k,want.get(k),observed.get(k)) for k in sorted(want.keys()|observed.keys()) if want.get(k)!=observed.get(k)]
        print(year,len(observed),"differing records",len(diff),diff[:6])
        bad+=len(diff)
    if bad:
        raise SystemExit("Check the source and parser before interpreting the trend.")


if __name__=="__main__":
    main(Path(sys.argv[1]))

