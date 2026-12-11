"""Create an editable UTF-8 Word document using the standard OOXML format."""
from xml.sax.saxutils import escape
from zipfile import ZipFile,ZIP_DEFLATED

def validate(args):
    title=args.get('title',''); paragraphs=args.get('paragraphs')
    if not isinstance(title,str) or len(title)>200 or not isinstance(paragraphs,list) or not 1<=len(paragraphs)<=200: raise ValueError('Word 文档需要标题和 1–200 段文字。')
    if any(not isinstance(p,str) or len(p)>4000 for p in paragraphs): raise ValueError('每段须为不超过 4,000 字的文字。')
    if any(ord(c)<32 and c not in '\n\r\t' for p in [title,*paragraphs] for c in p): raise ValueError('文档包含无效控制字符。')
    return title,paragraphs

def create_docx(path,args):
    title,paras=validate(args)
    def paragraph(text,style=''):
        value=escape(text).replace('\n','</w:t><w:br/><w:t xml:space="preserve">')
        return '<w:p>'+('<w:pPr><w:pStyle w:val="'+style+'"/></w:pPr>' if style else '')+'<w:r><w:t xml:space="preserve">'+value+'</w:t></w:r></w:p>'
    head='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    document=head+'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+(paragraph(title,'Title') if title else '')+''.join(paragraph(p) for p in paras)+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr></w:body></w:document>'
    styles=head+'<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:eastAsia="Microsoft YaHei"/><w:sz w:val="22"/></w:rPr></w:rPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style><w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:rPr><w:b/><w:sz w:val="36"/></w:rPr></w:style></w:styles>'
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',head+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
        z.writestr('_rels/.rels',head+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr('word/document.xml',document); z.writestr('word/styles.xml',styles)
        z.writestr('word/_rels/document.xml.rels',head+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
