"""Replay compact snapshots. Arrival time is independent from bibliographic time."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import sys
import json
import random
import copy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skill'))
from watch import replay,instant


def unfold(stream):
    windows=[]
    for batch in stream['batches']:
        rows=[]
        for source,info in batch['sources'].items():
            for i,ptr in enumerate(info['indices']):
                record=dict(stream['metadata'][ptr])
                assert record['source']==source
                record.update(observed_at=info['observed_at'],raw_position=i)
                rows.append(record)
        windows.append(dict(items=rows,start=batch['start'],end=batch['end'],
                            sources={s:{k:v for k,v in src.items() if k!='indices'}
                                     for s,src in batch['sources'].items()}))
    return dict(config=stream['config'],windows=windows)


def evaluate(stream):
    data=unfold(stream)
    report=replay(**data)
    output=[]
    for i,h in enumerate(report['history'],1):
        entries=[r for r in report['records'] if r['window']==i]
        counts=Counter(r['action'] for r in entries)
        fresh=[r["record"] for r in entries if r['action']=='first_seen' and r['record']['source']=='crossref']
        old=sum(instant(r["created"]) < instant(h["start"]) for r in fresh)
        output.append(dict(window=i,n=len(entries),actions=dict(counts),older_doi_registrations=old,
                           failed=[k for k,v in h['incomplete'].items() if v=='failed']))
    return data,report,output


def check(stream):
    data,report,output=evaluate(stream)
    expected=[e["event_id"] for e in report["outbox"]]
    assert len(set(expected))==len(expected)
    assert report['partial']
    for seed in range(5):
        test=copy.deepcopy(data)
        for w in test['windows']:
            random.Random(seed).shuffle(w['items'])
        assert [e["event_id"] for e in replay(**test)["outbox"]]==expected
    for i in range(1,len(data['windows'])):
        subset=replay(data['config'],data['windows'][:i])
        assert [e["event_id"] for e in subset["outbox"]]==[e["event_id"] for e in report['outbox'] if e['window']<=i]
    for row in output:print(row)
    print("Five reorderings and all prior prefixes agree. No notifications sent.")
    return output


if __name__=="__main__":
    check(json.loads(Path(__file__).with_name("stream.json").read_text(encoding="utf8")))

