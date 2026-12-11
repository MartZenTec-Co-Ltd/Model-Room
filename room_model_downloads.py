"""Hugging Face GGUF discovery/download; never imports or executes model repository code."""
import hashlib
import json
import os
from pathlib import Path,PurePosixPath
import re
import shutil
import urllib.parse
import urllib.request


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,request,fp,code,msg,headers,newurl):
        if urllib.parse.urlsplit(newurl).scheme!='https':
            raise ValueError('模型下载只允许 HTTPS 重定向。')
        redirected=super().redirect_request(request,fp,code,msg,headers,newurl)
        if redirected and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(request.full_url).netloc:
            redirected.remove_header('Authorization')
        return redirected


def open_url(url,token='',headers=None,timeout=30):
    if urllib.parse.urlsplit(url).scheme!='https':
        raise ValueError('模型下载只允许 HTTPS。')
    values={'User-Agent':'ModelRoom-beta-GGUF'}
    if token: values['Authorization']='Bearer '+token
    values.update(headers or {})
    return urllib.request.build_opener(SafeRedirect()).open(urllib.request.Request(url,headers=values),timeout=timeout)


def list_gguf(repo,token=''):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*',repo):
        raise ValueError('模型仓库请填写 owner/name。')
    with open_url('https://huggingface.co/api/models/'+repo+'?blobs=true',token) as response:
        data=json.load(response)
    revision=data.get('sha','')
    if not re.fullmatch(r'[0-9a-f]{40,64}',revision):
        raise ValueError('未取得可验证的模型仓库版本。')
    rows=[]
    for item in data.get('siblings',[]):
        name=item.get('rfilename','')
        path=PurePosixPath(name)
        if not name.lower().endswith('.gguf') or '\\' in name or ':' in name or path.is_absolute() or any(part in {'.','..'} for part in path.parts):
            continue
        lfs=item.get('lfs') or {}
        digest=lfs.get('sha256') or lfs.get('oid') or ''
        rows.append({'repo':repo,'revision':revision,'name':name,'size':lfs.get('size') or item.get('size') or 0,
                     'sha256':digest if re.fullmatch(r'[0-9a-f]{64}',digest) else ''})
    if not rows:
        raise ValueError('这个仓库未返回 GGUF 文件。')
    return rows


def download_gguf(item,directory,*,token='',cancel=None,progress=None):
    root=Path(directory).expanduser().resolve()
    name=PurePosixPath(item['name'])
    if name.is_absolute() or '..' in name.parts or '\\' in item['name'] or ':' in item['name'] or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*',item['repo']):
        raise ValueError('模型下载路径或仓库无效。')
    destination=(root/item['repo'].replace('/','--')/item['name']).resolve()
    if not destination.is_relative_to(root) or destination.suffix.lower()!='.gguf':
        raise ValueError('模型目标路径无效。')
    destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists():
        raise ValueError('同名模型已存在，请导入现有文件或选择其他下载目录。')
    partial=destination.with_name(destination.name+'.part')
    metadata=partial.with_name(partial.name+'.json')
    identity={key:item.get(key) for key in ('repo','revision','name','size','sha256')}
    if partial.exists():
        try: matches=json.loads(metadata.read_text())==identity
        except (OSError,ValueError): matches=False
        if not matches: raise ValueError('已有临时文件不属于当前下载，请选择其他目录。')
    else:
        metadata.write_text(json.dumps(identity),encoding='utf-8')
    offset=partial.stat().st_size if partial.exists() else 0
    size=int(item.get('size') or 0)
    if size and shutil.disk_usage(destination.parent).free < max(0,size-offset)+512*1024*1024:
        raise ValueError('下载目录的可用空间不足，请选择其他目录或更小的量化模型。')
    quoted='/'.join(urllib.parse.quote(part,safe='') for part in PurePosixPath(item['name']).parts)
    url='https://huggingface.co/'+item['repo']+'/resolve/'+item['revision']+'/'+quoted
    headers={'Range':f'bytes={offset}-'} if offset else {}
    with open_url(url,token,headers) as response:
        append=offset>0 and response.status==206
        if append and not response.headers.get('Content-Range','').startswith(f'bytes {offset}-'):
            raise ValueError('服务器返回了不匹配的续传位置。')
        if not append: offset=0
        with partial.open('ab' if append else 'wb') as output:
            written=offset
            while True:
                if cancel and cancel.is_set():
                    raise InterruptedError('下载已取消，保留分片以便续传。')
                chunk=response.read1(64*1024) if hasattr(response,'read1') else response.read(64*1024)
                if not chunk: break
                output.write(chunk); written+=len(chunk)
                if progress: progress(written,size)
    if size and partial.stat().st_size!=size:
        raise ValueError('模型文件大小不匹配，可稍后续传。')
    if expected:=item.get('sha256'):
        digest=hashlib.sha256()
        with partial.open('rb') as stream:
            while chunk:=stream.read(1024*1024): digest.update(chunk)
        if digest.hexdigest()!=expected:
            partial.unlink()
            metadata.unlink(missing_ok=True)
            raise ValueError('模型 SHA256 校验不匹配，已删除本次下载的临时分片。')
    with partial.open('rb') as stream:
        if stream.read(4)!=b'GGUF':
            partial.unlink()
            metadata.unlink(missing_ok=True)
            raise ValueError('返回的内容不是 GGUF 模型。')
    os.replace(partial,destination)
    metadata.unlink(missing_ok=True)
    return str(destination)
