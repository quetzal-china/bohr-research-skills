from pathlib import Path
import json
import re
import stat
from urllib.parse import urlsplit


def check(folder):
    files={}
    for path in folder.rglob("*"):
        if path.is_symlink() or getattr(path.lstat(),'st_file_attributes',0)&1024:
            raise ValueError("Link")
        if path.is_dir():
            if path.name in {'__pycache__','.git','.venv'}:
                raise ValueError(path)
            continue
        if not stat.S_ISREG(path.stat().st_mode) or path.suffix not in {'.csv','.json','.py','.md','.txt'}:
            raise ValueError(path)
        raw=path.read_bytes()
        body=raw.decode("utf8")
        if len(raw)>500000 or "\0" in body:
            raise ValueError(path)
        if path.suffix=='.json':
            json.loads(body)
        files[path.relative_to(folder).as_posix()]=len(raw)
    if len(files)>50 or sum(files.values())>2000000:
        raise ValueError("File or byte limit")
    header=(folder/'SKILL.md').read_text(encoding='utf8').split('---',2)
    if len(header)!=3 or header[0] or not all(re.search('^'+k+': +[^ \\n]',header[1],re.M) for k in ('name','description')):
        raise ValueError("Frontmatter")
    summary=(folder/'SUBMISSION.md').read_text(encoding='utf8')
    if not all('# '+word in summary for word in ['好任务','好作品','好效果']):
        raise ValueError("Summary")
    url=urlsplit((folder/'GITHUB_URL.txt').read_text(encoding='utf8').splitlines()[0])
    if url.scheme!='https' or url.netloc!='github.com' or not url.path.strip('/'):
        raise ValueError("GitHub project URL")
    print("PACK_CHECK PASS",len(files),"files",sum(files.values()),"bytes")


if __name__=="__main__":
    check(Path(__file__).resolve().parents[1]/'skill')
