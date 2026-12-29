"""Optional offline cross-check with RDFLib 7.6. No network publication."""
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from rdflib import Dataset, URIRef, Namespace, RDF, XSD

NP=Namespace("http://www.nanopub.org/nschema#")
V=Namespace("https://example.org/measurement-ledger/v1/")
P=Namespace("http://www.w3.org/ns/prov#")
DC=Namespace("http://purl.org/dc/terms/")


def only(values):
    (value,)=list(values)
    return value


def validate(folder):
    if not __debug__:
        raise RuntimeError("Run checks without -O")
    index=json.loads((folder/"index.json").read_text(encoding="utf8"))
    occupied=set()
    for record in index["records"]:
        raw=(folder/record["file"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==record["sha256"]
        ds=Dataset()
        ds.parse(data=raw.decode("utf8"),format="nquads")
        node,_,_,head=only(ds.quads((None,RDF.type,NP.Nanopublication,None)))
        assert str(node)==record["id"]
        headgraph=ds.graph(head)
        assert len(headgraph)==4
        parts=[only(headgraph.objects(node,p)) for p in (NP.hasAssertion,NP.hasProvenance,NP.hasPublicationInfo)]
        graphs={head,*parts}
        assert node not in graphs and len(graphs)==4 and all(isinstance(k,URIRef) for k in graphs)
        assert graphs=={q[3] for q in ds.quads((None,None,None,None))}
        assert not occupied.intersection(graphs|{node})
        occupied.update(graphs|{node})
        assertion,provenance,info=map(ds.graph,parts)
        cell,src=record["cell"],record["source"]
        subject,obj=only(assertion.subject_objects(V["reports/"+cell["relation"]]))
        assert obj not in occupied
        occupied.add(obj)
        assert str(only(assertion.objects(subject,V.label)))==cell["subject"]
        for field in ("unit","scope"):
            assert str(only(assertion.objects(obj,V[field])))==cell[field]
        for field in ("value","minus","plus"):
            values=list(assertion.objects(obj,V[field]))
            if field not in cell:
                assert not values
                continue
            value=only(values)
            assert value.datatype==XSD.decimal and value.toPython()==Decimal(cell[field])
        source=only(provenance.objects(parts[0],P.wasDerivedFrom))
        for field in ("locator","raw","basis"):
            assert str(only(provenance.objects(parts[0],V[field])))==cell[field]
        for field in ("version","sha256"):
            assert str(only(provenance.objects(source,V[field])))==src[field]
        for field,key in ((DC.title,"title"),(DC.issued,"year"),(DC.source,"url")):
            if key in src:
                assert str(only(provenance.objects(source,field)))==src[key]
        for ordinal,name in enumerate(src["authors"],1):
            assert str(only(provenance.objects(source,URIRef(str(RDF)+"_"+str(ordinal)))))==name
        assert only(info.objects(node,P.wasAttributedTo))==V.exporter
    print(len(index["records"]),"named graph sets independently read and matched")
    return len(index["records"])


if __name__=="__main__":
    import sys
    validate(Path(sys.argv[1]))

