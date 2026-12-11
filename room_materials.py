"""Local snapshots and explicit reference extraction. Never executes document macros."""
import base64,json,os,re,shutil
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile
import xml.etree.ElementTree as ET
from PIL import Image

TEXT={'.txt','.md','.json','.csv','.py','.js','.ts','.html','.css','.yaml','.yml','.log'}
IMAGES={'.png','.jpg','.jpeg','.webp','.bmp'}

def _extract(path):
    path=Path(path); suffix=path.suffix.lower()
    if suffix in TEXT: return path.read_text(encoding='utf-8-sig')[:60000]
    if suffix in {'.docx','.pptx'}:
        with ZipFile(path) as z:
            names=['word/document.xml'] if suffix=='.docx' else sorted((n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)),key=lambda n:int(re.search(r'(\d+)\.xml',n)[1]))
            output=[]; total=0
            for name in names[:100]:
                info=z.getinfo(name); total+=info.file_size
                if total>8*1024*1024: raise ValueError('文档解压文字超过 8 MB。')
                xml=z.read(name)
                if b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper(): raise ValueError('不支持带实体声明的文档。')
                tree=ET.fromstring(xml)
                output.append('\n'.join(n.text or '' for n in tree.iter() if n.tag.rsplit('}',1)[-1]=='t'))
            return '\n\n'.join(output)[:60000]
    raise ValueError('目前可读取 TXT、MD、JSON、代码、DOCX、PPTX 或图片；PDF 请先导出为文字。')

def extract(path):
    from zipfile import BadZipFile
    try: return _extract(path)
    except (BadZipFile,KeyError,ET.ParseError): raise ValueError('文档结构无效或已损坏。') from None

def snapshot(path,directory):
    source=Path(path).resolve(strict=True)
    if not source.is_file() or source.stat().st_size>20*1024*1024: raise ValueError('附件须为 20 MB 以内的文件。')
    root=Path(directory)/'materials'; root.mkdir(parents=True,exist_ok=True)
    identifier=uuid4().hex; target=root/(identifier+source.suffix.lower())
    text=''; kind='text'
    if source.suffix.lower() in IMAGES:
        kind='image'; target=root/(identifier+'.png')
        with Image.open(source) as original:
            if original.width*original.height>40_000_000: raise ValueError('图片像素过大。')
            picture=original.convert('RGB'); picture.thumbnail((2048,2048)); picture.info.clear(); picture.save(target,'PNG')
    else:
        text=extract(source)
        if not text.strip(): raise ValueError('文档没有可提取文字。')
        shutil.copyfile(source,target)
    return {'id':identifier,'name':source.name,'path':str(target),'kind':kind,'text':text}

def images_for(items):
    images=[i for i in items if i['kind']=='image']
    if len(images)>4: raise ValueError('每次最多发送 4 张图片。')
    result=[]
    for item in images:
        body=Path(item['path']).read_bytes()
        if len(body)>5*1024*1024: raise ValueError('压缩后图片超过 5 MB。')
        result.append({'mime':'image/png','data':base64.b64encode(body).decode()})
    return result

def reference_text(items):
    return '\n\n'.join('FILE '+i['name']+'\n'+i['text'][:20000] for i in items if i['kind']=='text')[:60000]

class Library:
    def __init__(self,store): self.store=store
    def items(self):
        try: return json.loads(self.store.setting('material_library','[]'))
        except ValueError: return []
    def add(self,items):
        existing=self.items(); ids={i['id'] for i in existing}
        existing.extend(i for i in items if i['id'] not in ids)
        self.store.set_settings(material_library=json.dumps(existing,ensure_ascii=False))
    def search(self,query):
        terms=query.casefold().split()
        scored=[(sum(i['text'].casefold().count(t) for t in terms),i) for i in self.items() if i['kind']=='text']
        return [i for score,i in sorted(scored,key=lambda x:x[0],reverse=True) if score][:5]

def import_history(path,store):
    source=Path(path)
    if source.stat().st_size>4*1024*1024: raise ValueError('对话导入上限 4 MB。')
    if source.suffix.lower()!='.json': raise ValueError('请导入本软件导出的 JSON 对话；MD/TXT 可作为资料附件导入。')
    data=json.loads(source.read_text(encoding='utf-8-sig'))
    rows=data.get('messages') if isinstance(data,dict) else None
    if not isinstance(rows,list) or len(rows)>5000: raise ValueError('对话格式无效或消息超过 5,000 条。')
    clean=[]
    for row in rows:
        if not isinstance(row,dict): raise ValueError('对话消息须为对象。')
        body=row.get('body',row.get('text','')); author=row.get('author',row.get('speaker','导入记录'))
        if not isinstance(body,str) or not isinstance(author,str): raise ValueError('对话字段无效。')
        clean.append((author[:100],body[:64000]))
    return clean
