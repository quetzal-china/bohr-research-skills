"""Descriptive sensitivity checks for recovering a program block, program membership only."""
from collections import Counter
from itertools import product
from math import comb, sqrt
import json
from pathlib import Path
from demo import HERE, compare
from triage import bm25

METHODS=("expanded","facets")
YEARS=("2021","2022")
BUDGETS=(3,6,10,15,20)


def wilson(hit,n):
    if not 0<=hit<=n or n==0:
        raise ValueError("Wilson interval requires an observed denominator")
    z=1.959963984540054
    p=hit/n
    scale=1+z*z/n
    center=(p+z*z/(2*n))/scale
    radius=z*sqrt((p*(1-p)+z*z/(4*n))/n)/scale
    return [max(0,center-radius),min(1,center+radius)]


def exact_p(a,b):
    if a<0 or b<0:
        raise ValueError("Negative discordance")
    n=a+b
    return min(1.0,2*sum(comb(n,j) for j in range(min(a,b)+1))/(2**n))


def swap_p(differences):
    observed=abs(sum(differences))
    allocations=product((-1,1),repeat=len(differences))
    count=sum(abs(sum(s*d for s,d in zip(signs,differences)))>=observed for signs in allocations)
    return count/(2**len(differences))


def membership_rho(scores,reference):
    """Spearman via descending midranks (reoriented so a high value favors early retrieval)."""
    multiplicity=Counter(scores.values())
    rank={}
    before=0
    for value in sorted(multiplicity,reverse=True):
        n=multiplicity[value]
        rank[value]=before+(n+1)/2
        before+=n
    center=(before+1)/2
    expected=len(reference)/len(scores)
    x=[center-rank[v] for v in scores.values()]
    y=[int(i in reference)-expected for i in scores]
    scale=sqrt(sum(a*a for a in x)*sum(b*b for b in y))
    return sum(a*b for a,b in zip(x,y))/scale if scale else None


def describe(snapshot):
    reports=compare(snapshot)
    years={}
    for year,annual in snapshot.items():
        r=reports[year]
        ref=set(annual["reference"])
        vectors={"expanded":bm25(annual["features"],"expanded"),
                 "facets":{x["id"]:tuple(x["vector"]) if x["decision"]!="exclude" else (0,)
                           for x in r["queue"]["rows"]}}
        year_report={}
        selected={}
        for name in METHODS:
            ordered=r["orders"][name]
            checks={}
            for k in BUDGETS:
                hits=len(set(ordered[:k])&ref)
                checks[k]={"hits":hits,"enrichment":(hits/k)/(len(ref)/len(ordered))}
            selected[name]=set(ordered[:10])
            year_report[name]={"budgets":checks,"wilson_95_at_10":wilson(checks[10]["hits"],len(ref)),
                               "rho":membership_rho(vectors[name],ref)}
        a,b=selected["facets"],selected["expanded"]
        years[year]={"n":r["n"],"reference_n":len(ref),"methods":year_report,
                     "both":len(a&b&ref),"facets_only":len((a-b)&ref),"expanded_only":len((b-a)&ref),
                     "neither":len(ref-(a|b)),
                     "inspect":[{"id":i,"facets_rank":r["orders"]["facets"].index(i)+1,
                                 "expanded_rank":r["orders"]["expanded"].index(i)+1,"in_program":i in ref}
                                for i in sorted((a^b)|(ref-a),key=int)]}
    held={key:sum(years[y][key] for y in YEARS) for key in ("both","facets_only","expanded_only","neither")}
    held["exact_two_sided"]=exact_p(held["facets_only"],held["expanded_only"])
    held["swap_years_two_sided"]=swap_p([years[y]["facets_only"]-years[y]["expanded_only"] for y in YEARS])
    return {"annual":years,"earlier_years_at_10":held}


def main():
    data=json.loads((HERE/"projection.json").read_text(encoding="utf8"))
    report=describe(data)
    for y,d in report["annual"].items():
        print(y,d["reference_n"],"program entries")
        for method,r in d["methods"].items():
            print(method,"hits", [r["budgets"][k]["hits"] for k in BUDGETS],
                  "enrichment", [round(r["budgets"][k]["enrichment"],2) for k in BUDGETS],
                  "Wilson95", [round(x,4) for x in r["wilson_95_at_10"]],"rho",round(r["rho"],4))
        if y in YEARS:
            print("audit",d["inspect"])
    print(report["earlier_years_at_10"])
    print("Exploratory. Two earlier years, session proxy, overlapping candidate pools across budgets.")


if __name__=="__main__":
    main()

