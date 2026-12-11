"""Editable OOXML slides, created locally without Office or remote services."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from xml.sax.saxutils import escape

P='http://schemas.openxmlformats.org/presentationml/2006/main'
A='http://schemas.openxmlformats.org/drawingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
REL='http://schemas.openxmlformats.org/package/2006/relationships'
HEAD='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'

def validate(spec):
    slides=spec.get('slides')
    if not isinstance(slides,list) or not 1<=len(slides)<=30: raise ValueError('PPT 需要 1–30 页。')
    for slide in slides:
        if not isinstance(slide,dict) or not isinstance(slide.get('title'),str) or not 1<=len(slide['title'])<=80: raise ValueError('每页标题为 1–80 字。')
        bullets=slide.get('bullets',[])
        if not isinstance(bullets,list) or len(bullets)>6 or not all(isinstance(b,str) and len(b)<=160 for b in bullets): raise ValueError('每页最多 6 段，每段最多 160 字。')
        if any(ord(c)<32 and c not in '\n\r\t' for text in [slide['title'],*bullets] for c in text): raise ValueError('PPT 内容包含无效控制字符。')
        import math
        lines=sum(max(1,math.ceil(sum(2 if ord(c)>255 else 1 for c in b)/68)) for b in bullets)
        if lines>16: raise ValueError('本页文字过多，请拆成多页。')
    return slides

def relationships(rows):
    return HEAD+f'<Relationships xmlns="{REL}">'+''.join(f'<Relationship Id="{identifier}" Type="{R}/{kind}" Target="{target}"/>' for identifier,kind,target in rows)+'</Relationships>'

GROUP='<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
def shape(identifier,name,texts,x,y,w,h,size,color):
    paragraphs=''.join('<a:p><a:pPr marL="0" indent="0"><a:spcAft><a:spcPts val="1400"/></a:spcAft></a:pPr><a:r><a:rPr lang="zh-CN" sz="'+str(size)+'"><a:solidFill><a:srgbClr val="'+color+'"/></a:solidFill><a:latin typeface="Aptos"/><a:ea typeface="Microsoft YaHei"/></a:rPr><a:t>'+escape(text)+'</a:t></a:r><a:endParaRPr lang="zh-CN"/></a:p>' for text in texts)
    return f'<p:sp><p:nvSpPr><p:cNvPr id="{identifier}" name="{name}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>{paragraphs}</p:txBody></p:sp>'

def create_pptx(path,spec):
    slides=validate(spec); path=Path(path)
    namespaces=f'xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"'
    overrides=[('/ppt/presentation.xml','presentation'),('/ppt/slideMasters/slideMaster1.xml','slideMaster'),('/ppt/slideLayouts/slideLayout1.xml','slideLayout')]
    overrides.extend((f'/ppt/slides/slide{i}.xml','slide') for i in range(1,len(slides)+1))
    content=HEAD+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
    content+=''.join(f'<Override PartName="{name}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.{kind}+xml"/>' if kind!='presentation' else f'<Override PartName="{name}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>' for name,kind in overrides)
    content+='<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/></Types>'
    colors='<a:dk1><a:srgbClr val="172033"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="334155"/></a:dk2><a:lt2><a:srgbClr val="F3F6FC"/></a:lt2>'+''.join(f'<a:accent{i}><a:srgbClr val="{c}"/></a:accent{i}>' for i,c in enumerate(('5262D5','16A6A1','E6A348','8B5CF6','EC4899','64748B'),1))+'<a:hlink><a:srgbClr val="5262D5"/></a:hlink><a:folHlink><a:srgbClr val="8B5CF6"/></a:folHlink>'
    fonts=''.join(f'<a:{kind}><a:latin typeface="Aptos"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface="Arial"/></a:{kind}>' for kind in ('majorFont','minorFont'))
    fill='<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    theme=HEAD+f'<a:theme xmlns:a="{A}" name="Model Room"><a:themeElements><a:clrScheme name="Model Room">{colors}</a:clrScheme><a:fontScheme name="Model Room">{fonts}</a:fontScheme><a:fmtScheme name="Model Room"><a:fillStyleLst>{fill*3}</a:fillStyleLst><a:lnStyleLst>'+('<a:ln w="12700">'+fill+'<a:prstDash val="solid"/></a:ln>')*3+'</a:lnStyleLst><a:effectStyleLst>'+('<a:effectStyle><a:effectLst/></a:effectStyle>')*3+f'</a:effectStyleLst><a:bgFillStyleLst>{fill*3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',content); z.writestr('_rels/.rels',relationships([('rId1','officeDocument','ppt/presentation.xml')]))
        pres=HEAD+f'<p:presentation {namespaces}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rIdMaster"/></p:sldMasterIdLst><p:sldIdLst>'+''.join(f'<p:sldId id="{255+i}" r:id="rId{i}"/>' for i in range(1,len(slides)+1))+'</p:sldIdLst><p:sldSz cx="12192000" cy="6858000" type="screen16x9"/><p:notesSz cx="6858000" cy="9144000"/><p:defaultTextStyle/></p:presentation>'
        z.writestr('ppt/presentation.xml',pres); z.writestr('ppt/_rels/presentation.xml.rels',relationships([('rIdMaster','slideMaster','slideMasters/slideMaster1.xml')]+[(f'rId{i}','slide',f'slides/slide{i}.xml') for i in range(1,len(slides)+1)]))
        z.writestr('ppt/theme/theme1.xml',theme)
        z.writestr('ppt/slideMasters/slideMaster1.xml',HEAD+f'<p:sldMaster {namespaces}><p:cSld><p:spTree>{GROUP}</p:spTree></p:cSld><p:clrMap accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" bg1="lt1" bg2="lt2" folHlink="folHlink" hlink="hlink" tx1="dk1" tx2="dk2"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rIdLayout"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>')
        z.writestr('ppt/slideMasters/_rels/slideMaster1.xml.rels',relationships([('rIdLayout','slideLayout','../slideLayouts/slideLayout1.xml'),('rIdTheme','theme','../theme/theme1.xml')]))
        z.writestr('ppt/slideLayouts/slideLayout1.xml',HEAD+f'<p:sldLayout {namespaces} type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{GROUP}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
        z.writestr('ppt/slideLayouts/_rels/slideLayout1.xml.rels',relationships([('rIdMaster','slideMaster','../slideMasters/slideMaster1.xml')]))
        for i,slide in enumerate(slides,1):
            title=shape(2,'Title',[slide['title']],650000,600000,10800000,1000000,3200,'172033')
            import math
            bullets=slide.get('bullets',[])
            lines=sum(max(1,math.ceil(sum(2 if ord(c)>255 else 1 for c in b)/68)) for b in bullets)
            size=max(1400,min(2200,int((310-14*len(bullets))/max(1,lines)*100)))
            body=shape(3,'Body',['• '+b for b in bullets],700000,1950000,10700000,4200000,size,'334155')
            footer=shape(4,'Page',[f'{i:02d} / {len(slides):02d}  ·  Model Room'],750000,6300000,10000000,320000,1000,'64748B')
            z.writestr(f'ppt/slides/slide{i}.xml',HEAD+f'<p:sld {namespaces}><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="F3F6FC"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{GROUP}{title}{body}{footer}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
            z.writestr(f'ppt/slides/_rels/slide{i}.xml.rels',relationships([('rIdLayout','slideLayout','../slideLayouts/slideLayout1.xml')]))
    return str(path)
