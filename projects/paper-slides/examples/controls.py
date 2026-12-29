"""Replace each table reference once with every other cell, retaining the intended axes."""
from copy import deepcopy
from itertools import permutations
from demo import facts,load,HERE,compile_pages


def audit():
    data=load(HERE/"bert.json")
    rows=facts(data)
    columns=list(data["rows"])
    coordinates={f"{code}{j}":(j,i) for i,code in enumerate("abcd") for j in range(5)}
    table={"label":"Development metric","conditions":columns,
           "rows":{m:[f"{c}{j}" for c in "abcd"] for j,m in enumerate(data["metrics"])}}
    document={"audience":"Ablation seminar","seconds":60,"max_slides":1,"slides":[
        {"role":"evidence","fields":{"Title":"Development set"},"seconds":60,
         "notes":"Read one task at a time.","matrix":table}]}
    good=compile_pages(rows,document)["pages"][0]["table"]
    errors=0
    collisions=[]
    for intended,actual in permutations(coordinates,2):
        a,b=coordinates[intended]
        x,y=coordinates[actual]
        altered=deepcopy(document)
        value=altered["slides"][0]["matrix"]["rows"][data["metrics"][a]]
        value[b]=actual
        if good[a+1][b+1]==good[x+1][y+1]:
            collisions.append([intended,actual,good[a+1][b+1]])
        try:
            compile_pages(rows,altered)
        except ValueError as e:
            assert "wrong row or metric" in str(e)
            errors+=1
    assert errors==380 and len(collisions)==4
    return {"single_cell_controls":380,"numeric_disagreements":380-len(collisions),
            "axis_disagreements":errors,"same_value_wrong_axis":collisions}


if __name__=="__main__":
    print(audit())

