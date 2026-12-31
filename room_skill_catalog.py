"""Search and install declarative skills; never execute downloaded code."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from room_native_skills import markdown_skill

MAX_SKILL = 64 * 1024

def directory(store):
    from room_core import data_dir
    value=store.setting('skill_download_directory','')
    return Path(value) if value else data_dir()/'skills'

def set_directory(store,value):
    if value:
        path=Path(value).expanduser()
        if not path.is_absolute() or not path.is_dir() or path.is_symlink() or getattr(path,'is_junction',lambda:False)():
            raise ValueError('请选择本机可写的技能目录。')
        with tempfile.NamedTemporaryFile(dir=path,prefix='.modelroom-check-'): pass
        value=str(path.resolve(strict=True))
    store.set_settings(skill_download_directory=value)

def library(store):
    try: saved=json.loads(store.setting('agent_skills','[]'))
    except ValueError: saved=[]
    # Earlier versions included copies of downloaded and built-in skills in the import list.
    saved=[s for s in saved if isinstance(s,dict) and s.get('name') and not s.get('native') and not (s.get('source') and s.get('sha256'))] if isinstance(saved,list) else []
    return saved+installed(directory(store))

def search(query):
    if not isinstance(query,str) or not 2 <= len(query.strip()) <= 120:
        raise ValueError('技能检索内容须为 2–120 字。')
    params=urlencode({'q':query.strip()+' topic:agent-skills','per_page':10})
    req=Request('https://api.github.com/search/repositories?'+params,headers={'User-Agent':'ModelRoom-Agent','Accept':'application/vnd.github+json'})
    with urlopen(req,timeout=15) as response:
        data=response.read(256*1024+1)
    if len(data)>256*1024: raise ValueError('检索结果过大。')
    rows=json.loads(data).get('items',[])
    return [{'name':r.get('full_name',''), 'url':r.get('html_url',''), 'description':(r.get('description') or '')[:300]} for r in rows[:10]]

def parse_skill(text):
    if not isinstance(text,str) or not text.strip() or len(text.encode('utf-8'))>MAX_SKILL:
        raise ValueError('技能内容须为非空 Markdown，且不超过 64 KB。')
    with tempfile.TemporaryDirectory(prefix='modelroom-skill-') as tmp:
        path=Path(tmp)/'SKILL.md'; path.write_text(text,encoding='utf-8')
        return markdown_skill(path)

def install(directory, text, source):
    if not isinstance(source,str) or not re.fullmatch(r'https://[^\s]{1,1000}',source):
        raise ValueError('请提供技能的 HTTPS 来源。')
    skill=parse_skill(text)
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    if directory.is_symlink() or getattr(directory,'is_junction',lambda:False)(): raise ValueError('技能目录不允许符号链接。')
    sha=hashlib.sha256(text.encode('utf-8')).hexdigest()
    skill.update(source=source,sha256=sha,keywords=[])
    path=directory/(sha+'.json')
    if path.exists(): raise ValueError('技能已安装。')
    with path.open('x',encoding='utf-8') as out: json.dump(skill,out,ensure_ascii=False,indent=2)
    return {'installed':skill['name'],'sha256':sha,'source':source}

def installed(directory):
    directory=Path(directory)
    if directory.is_symlink() or not directory.is_dir() or getattr(directory,'is_junction',lambda:False)(): return []
    result=[]
    for path in sorted(p for p in directory.glob('*.json') if re.fullmatch('[a-f0-9]{64}',p.stem))[:100]:
        if path.is_symlink() or path.stat().st_size>128*1024: continue
        try:
            row=json.loads(path.read_text(encoding='utf-8'))
            if (isinstance(row,dict) and row.get('sha256')==path.stem and isinstance(row.get('name'),str)
                and isinstance(row.get('instructions'),str) and isinstance(row.get('tools',[]),list)
                and all(isinstance(t,str) for t in row.get('tools',[]))):
                result.append(row)
        except (OSError,ValueError,UnicodeError): continue
    return result
