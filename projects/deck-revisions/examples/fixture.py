"""Small native OOXML test fixture. No binary assets or network required."""
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

P="http://schemas.openxmlformats.org/presentationml/2006/main"
A="http://schemas.openxmlformats.org/drawingml/2006/main"
R="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
XMLNS=f'xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"'
PREFIX='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
MIME="application/vnd.openxmlformats-officedocument."
REFERENCE="https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_mm_mlo.csv"


def tree(content):
    return ('<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>'
            '</p:nvGrpSpPr><p:grpSpPr/>'+content+'</p:spTree>')


def rels(*links):
    body="".join(f'<Relationship Id="rId{i}" Type="{R}/{kind}" Target="{target}"/>'
                 for i,(kind,target) in enumerate(links,1))
    return '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+body+'</Relationships>'


def box(sid,name,lines,y,h,size,color,notes=False):
    shape=f'<p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr txBox="1"/>'
    shape+='<p:nvPr><p:ph type="body" idx="1"/></p:nvPr>' if notes else '<p:nvPr/>'
    transform=(f'<a:xfrm><a:off x="670560" y="{int(y*914400)}"/>'
               f'<a:ext cx="10800000" cy="{int(h*914400)}"/></a:xfrm>')
    pars=""
    for j,parts in enumerate(lines):
        runs=""
        for text,bold in parts:
            c="0A7166" if bold and sid!=2 else color
            style=(f'<a:rPr lang="en-US" sz="{size*100}" b="{int(bold)}">'
                   f'<a:solidFill><a:srgbClr val="{c}"/></a:solidFill>'
                   '<a:latin typeface="Liberation Sans"/></a:rPr>')
            runs+=f'<a:r>{style}<a:t>{escape(text)}</a:t></a:r>'
        bullet='<a:buChar char="•"/>' if notes and j in (1,5) else '<a:buNone/>'
        pars+='<a:p><a:pPr>'+bullet+'</a:pPr>'+runs+'</a:p>'
    return (f'<p:sp><p:nvSpPr>{shape}</p:nvSpPr><p:spPr>{transform}'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr lIns="0" tIns="0" rIns="0" bIns="0"/><a:lstStyle/>{pars}</p:txBody></p:sp>')


def theme():
    palette=['172E30','FFFFFF','204447','F0F4F3','0A7166','943814','6E6380','356594','4A8159','5C5652','185A89','643C78']
    keys=['dk1','lt1','dk2','lt2',*[f'accent{i}' for i in range(1,7)],'hlink','folHlink']
    colors=''.join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k,v in zip(keys,palette))
    font='<a:latin typeface="Liberation Sans"/><a:ea typeface=""/><a:cs typeface=""/>'
    fill='<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    line=f'<a:ln w="12700">{fill}<a:prstDash val="solid"/></a:ln>'
    effect='<a:effectStyle><a:effectLst/></a:effectStyle>'
    return (f'<a:theme xmlns:a="{A}" name="Field notes"><a:themeElements>'
            f'<a:clrScheme name="Field notes">{colors}</a:clrScheme><a:fontScheme name="Sans">'
            f'<a:majorFont>{font}</a:majorFont><a:minorFont>{font}</a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="Simple"><a:fillStyleLst>{fill*3}</a:fillStyleLst>'
            f'<a:lnStyleLst>{line*3}</a:lnStyleLst><a:effectStyleLst>{effect*3}</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{fill*3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')


def original(path,spread,raw,adjusted):
    parts={}
    types={}
    def add(part,category,value):
        parts[part]=value
        types[part]=MIME+("theme+xml" if category=="theme" else "presentationml."+category+"+xml")
    parts['_rels/.rels']=rels(("officeDocument","ppt/presentation.xml"))
    # Intentionally use display order 2,1 so a script guessing part names edits the wrong page.
    add('ppt/presentation.xml','presentation.main',
        f'<p:presentation {XMLNS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        '<p:notesMasterIdLst><p:notesMasterId r:id="rId2"/></p:notesMasterIdLst>'
        '<p:sldIdLst><p:sldId id="258" r:id="rId4"/><p:sldId id="257" r:id="rId3"/></p:sldIdLst>'
        '<p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    parts['ppt/_rels/presentation.xml.rels']=rels(('slideMaster','slideMasters/slideMaster1.xml'),
            ('notesMaster','notesMasters/notesMaster1.xml'),('slide','slides/slide1.xml'),('slide','slides/slide2.xml'))
    cmap=('<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
          'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>')
    base='<p:cSld>'+tree('')+'</p:cSld>'
    add('ppt/slideMasters/slideMaster1.xml','slideMaster',
        f'<p:sldMaster {XMLNS}>{base}{cmap}<p:sldLayoutIdLst>'
        '<p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
    parts['ppt/slideMasters/_rels/slideMaster1.xml.rels']=rels(
            ('slideLayout','../slideLayouts/slideLayout1.xml'),('theme','../theme/theme1.xml'))
    add('ppt/slideLayouts/slideLayout1.xml','slideLayout',f'<p:sldLayout {XMLNS} type="blank">{base}</p:sldLayout>')
    parts['ppt/slideLayouts/_rels/slideLayout1.xml.rels']=rels(('slideMaster','../slideMasters/slideMaster1.xml'))
    add('ppt/notesMasters/notesMaster1.xml','notesMaster',f'<p:notesMaster {XMLNS}>{base}{cmap}</p:notesMaster>')
    parts['ppt/notesMasters/_rels/notesMaster1.xml.rels']=rels(('theme','../theme/theme1.xml'))
    add('ppt/theme/theme1.xml','theme',theme())
    for page,i in enumerate([2,1],1):
        title="Two measures of CO₂ at Mauna Loa" if page==1 else "Seasonal adjustment changes the direction"
        sub="January 2024" if page==1 else "July minus June 2024"
        label="Daily variability" if page==1 else "Seasonally adjusted change"
        amount=f"{spread:.2f}" if page==1 else f"{adjusted:.2f}"
        desc=("This standard deviation describes day-to-day variation." if page==1 else
              f"The monthly mean fell by {abs(raw):.2f} ppm before seasonal adjustment.")
        cue=("Ask which quantity the number describes." if page==1 else
             "Separate the two monthly series before comparing them.")
        surface=box(2,"Title",[[(title,True)]],0.62,0.8,34,"172E30")
        surface+=box(3,"Subtitle",[[(sub,False)]],1.55,0.55,22,"4B6365")
        surface+=box(4,"Finding",[[(label+"  ",False),(amount,True),(" ppm",False)]],3.05,0.83,31,"172E30")
        surface+=box(5,"Context",[[(desc,False)]],4.1,1.25,21,"244245")
        surface+=box(6,"Source",[[("NOAA Global Monitoring Laboratory, Mauna Loa monthly CO₂, 2024",False)]],6.88,0.36,11,"4B6365")
        ns=box(7,"Presenter notes",[[("Notes",True)],[(cue,False)],[],[],[("Sources",True)],
            [(REFERENCE,False)]],1,4,14,"172E30",True)
        add(f'ppt/slides/slide{i}.xml','slide',f'<p:sld {XMLNS}><p:cSld>{tree(surface)}</p:cSld></p:sld>')
        add(f'ppt/notesSlides/notesSlide{i}.xml','notesSlide',f'<p:notes {XMLNS}><p:cSld>{tree(ns)}</p:cSld></p:notes>')
        parts[f'ppt/slides/_rels/slide{i}.xml.rels']=rels(
            ('slideLayout','../slideLayouts/slideLayout1.xml'),('notesSlide',f'../notesSlides/notesSlide{i}.xml'))
        parts[f'ppt/notesSlides/_rels/notesSlide{i}.xml.rels']=rels(
            ('notesMaster','../notesMasters/notesMaster1.xml'),('slide',f'../slides/slide{i}.xml'))
    entries="".join(f'<Override PartName="/{k}" ContentType="{v}"/>' for k,v in types.items())
    parts['[Content_Types].xml']=('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'+entries+'</Types>')
    with ZipFile(path,'x',compression=ZIP_DEFLATED) as z:
        for name,content in parts.items():
            z.writestr(name,(PREFIX+content).encode("utf8"))

