"""Offline subscription ledger. Never sends alerts or changes input records."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from collections import defaultdict
import json
import argparse
import re
import unicodedata


def instant(value):
    point = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not point.tzinfo:
        raise ValueError("Window boundaries and observed_at need a timezone")
    return point.astimezone(timezone.utc)


def plain(value):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold()))


def doi(value):
    key = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi.org/)", "", value.strip().lower())
    return key if re.fullmatch(r"10\.[0-9]{4,9}/[^\s]+", key) else ""


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,separators=(",",":")).encode()).hexdigest()


def identity(item):
    keys=set()
    if item.get("doi"):
        canonical=doi(item["doi"])
        if not canonical:
            raise ValueError("malformed_doi")
        if not canonical.startswith("10.48550/arxiv."):
            keys.add("doi:"+canonical)
    version=None
    if item.get("doi") and canonical.startswith("10.48550/arxiv."):
        m=re.fullmatch(r"10\.48550/arxiv\.(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(?:v([1-9]\d*))?",canonical)
        if not m:
            raise ValueError("malformed_arxiv_doi")
        keys.add("arxiv:"+m[1])
        if m[2]:
            version=int(m[2])
    if item.get("arxiv"):
        match=re.fullmatch(r"(\d{4}\.\d{4,5}|[a-z.-]+/\d{7})(?:v([1-9]\d*))?",item["arxiv"].lower())
        if not match:
            raise ValueError("malformed_arxiv")
        keys.add("arxiv:"+match[1])
        if match[2]:
            if version and version!=int(match[2]):
                raise ValueError("inconsistent_versions")
            version=int(match[2])
    if len([k for k in keys if k.startswith("arxiv:")])>1:
        raise ValueError("inconsistent_identifiers")
    if not keys and item.get("local_id"):
        keys.add("local:"+item["source"]+":"+item["local_id"])
    if not keys:
        raise ValueError("missing_identifier")
    return sorted(keys),version


def soft(row):
    title=plain(row["title"])
    author=plain(row.get("first_family",""))
    return (title,author) if title and author else None


def replay(config,windows):
    """Full deterministic replay from the first window. Late observations use arrival time."""
    if not config.get("subscription") or not config.get("sources"):
        raise ValueError("Specify subscription and source ids")
    terms=[plain(x) for x in config.get("any_title",[])]
    if "" in terms:raise ValueError("Empty topic keyword")
    known, families, versions, notices = {},defaultdict(set),{},set()
    log, history, outbox = [],[],[]
    last_end=None
    missing_since={}
    titles={}
    deferred={}
    for window in windows:
        start, end=map(instant,[window["start"],window["end"]])
        if end<=start or (last_end is not None and start!=last_end):
            raise ValueError("Supply contiguous ascending [start,end) windows including incomplete ones")
        last_end=end
        sources=window["sources"]
        incomplete={s:sources.get(s,{}).get("status","missing") for s in config["sources"]
                    if sources.get(s,{}).get("status")!="ok"}
        summary=dict(start=start.isoformat(),end=end.isoformat(),incomplete=incomplete,
                     observations=len(window["items"]),sources=sources,snapshot_sha256=digest(window))
        for src in incomplete:
            missing_since.setdefault(src,start.isoformat())
        history.append(summary)
        events=[]
        for number,item in enumerate(window["items"],1):
            e=dict(window=len(history),row=number,record=item)
            log.append(e)
            if not all(isinstance(item.get(k),str) and item[k].strip() for k in
                       ("source","title","locator","observed_at")):
                e["action"]="review_missing_fields"
                continue
            try:
                at=instant(item["observed_at"])
                keys,version=identity(item)
            except (AttributeError,TypeError,ValueError) as err:
                e.update(action="review_record",reason=str(err))
                continue
            if not start<=at<end:
                e["action"]="review_window"
                continue
            if item["source"] not in config["sources"] or item["source"] not in sources:
                e["action"]="review_source"
                continue
            if sources[item["source"]].get("status") not in {"ok","partial"}:
                e["action"]="review_failed_source"
                continue
            e["keys"]=keys
            events.append((at,number,keys,version,item,e))
        def chronology(arg):
            at, rownum, keys, version, raw, _=arg
            return at,bool(raw.get('notice')),keys[0],version or 0,keys,digest(raw),rownum
        for at,_,keys,version,item,e in sorted(events,key=chronology):
            if item.get("notice") and item.get("target_doi"):
                target=doi(item["target_doi"]) if isinstance(item["target_doi"],str) else ""
                target_key="doi:"+target
                if target.startswith("10.48550/arxiv."):
                    target_key="arxiv:"+re.sub(r"v[1-9]\d*$","",target.split("arxiv.",1)[1])
                if target_key not in known:
                    e["action"]="review_unresolved_notice_target"
                    continue
                e.update(notice_source=keys, target=target_key)
                keys=[target_key]
                version=None
            existing={known[k] for k in keys if k in known}
            if len(existing)>1:
                e["action"]="review_duplicate_bridge"
                continue
            if not isinstance(item.get("first_family",""),str):
                e["action"]="review_invalid_author"
                continue
            sig=soft(item)
            possible=sorted(families.get(sig,set())-existing) if sig else []
            current_title=plain(item["title"])
            match=[w for w in terms if (" "+w+" " in " "+current_title+" ")
                   or (re.search("[一-鿿]",w) and w in current_title)]
            e.update(matched=match)
            if terms and not match and not existing and not possible and not item.get("notice") and not item.get("resolution"):
                e["action"]="off_topic"
                continue
            stable=next(iter(existing),keys[0])
            e["key"]=stable

            if existing and not set(keys).issubset(known) and any(
                    k.startswith("doi:") and k not in known for k in keys):
                e["action"]="review_identifier_link"
                continue
            if any(k.startswith("arxiv:") and k not in known for k in keys) and existing:
                e["action"]="review_identifier_link"
                continue
            notice=item.get("notice")
            if notice and (notice not in ("withdrawn","correction","retracted") or not item.get("notice_evidence")):
                e["action"]="review_notice"
                continue
            if notice and not existing:
                e["action"]="review_unresolved_notice_target"
                continue
            decision=item.get("resolution")
            if decision and (decision not in ("distinct","linked") or not item.get("resolution_evidence")):
                e["action"]="review_resolution"
                continue
            if decision=="linked":
                parent=item.get("link_to")
                if not isinstance(parent,str) or parent not in known or (existing and known[parent] not in existing):
                    e["action"]="review_unknown_parent"
                    continue
                if not existing:
                    for k in keys:
                        known[k]=known[parent]
                        deferred.pop(k,None)
                    e.update(action="linked",key=known[parent])
                    continue
            if decision=="distinct":
                possible=[]
                for k in keys:deferred.pop(k,None)
            if not existing and any(k in deferred for k in keys):
                e.update(action="pending_link_repeat",candidates=sorted(set().union(*(deferred.get(k,set()) for k in keys))))
                if notice:
                    e["action"]="review_notice_link"
                continue
            if not existing and possible:
                for k in keys:deferred[k]=set(possible)
                e.update(action="review_publication_link",candidates=possible)
                continue
            if existing and sig and families.get(sig) and stable not in families[sig] and not notice:
                e["action"]="review_title_collision"
                continue
            prev=versions.get(stable,0)
            if existing and current_title!=titles.get(stable) and not notice and not (version and version!=prev):
                e["action"]="review_metadata_change"
                continue
            for k in keys:
                known[k]=stable
            if not existing or (version and version>prev):
                titles[stable]=current_title
            if sig and not notice:families[sig].add(stable)
            if version:versions[stable]=max(prev,version)
            if notice:
                action=notice
                event=[stable,notice,item.get("notice_id") or item["notice_evidence"]]
            elif not existing:
                action="first_seen"
                event=[stable,"first_seen"]
            elif version and version>prev and prev:
                action="revision"
                event=[stable,"revision",version]
                e["previous_version"]=prev
            else:
                e["action"]=("older_version" if version and version<prev else
                             "version_resolved" if version and not prev else "repeat")
                continue
            key=digest([config["subscription"],event])
            e["event_id"]=key
            if key in notices:
                e["action"]="repeat"
                continue
            notices.add(key)
            e["action"]=action
            outbox.append(dict(event_id=key,window=len(history),row=e["row"],kind=action,
                               title=item["title"],locator=item["locator"],key=stable,
                               delivery="draft_only"))
    review=sum(r["action"].startswith("review_") for r in log)
    return dict(subscription=config,history=history,records=log,outbox=outbox,
                review_count=review,partial=not history or bool(review or any(w["incomplete"] for w in history)),
                identity_count=len(set(known.values())),recheck_from=missing_since,through=last_end.isoformat() if last_end else None)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous",type=Path,help="Prior report, to suppress drafts already prepared")
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    data=json.loads(args.source.read_text(encoding="utf-8-sig"))
    result=replay(data["config"],data["windows"])
    if args.previous:
        prev=json.loads(args.previous.read_text(encoding="utf-8-sig"))
        if prev["subscription"]!=result["subscription"] or prev["history"]!=result["history"][:len(prev["history"])]:
            parser.error("Changed configuration or historical input. Reconcile the full replay first.")
        already={draft["event_id"] for draft in prev["outbox"]}
        result["new_drafts"]=[draft for draft in result["outbox"] if draft["event_id"] not in already]
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x",encoding="utf8") as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2)
    print("drafts",len(result["outbox"]),"review",result["review_count"],"partial",result["partial"])


if __name__=="__main__":main()

