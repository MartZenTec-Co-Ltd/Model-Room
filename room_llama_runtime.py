"""Install an explicitly requested official llama.cpp Windows runtime after SHA256 verification."""
import hashlib
import json
import os
from pathlib import Path,PurePosixPath
import re
import shutil
import tempfile
from zipfile import ZipFile
from room_model_downloads import open_url


def install_runtime(flavor,directory):
    if os.name!='nt' or flavor not in {'cpu','vulkan'}:
        raise ValueError('这个引擎下载入口目前仅支持 Windows x64 CPU / Vulkan。')
    with open_url('https://api.github.com/repos/ggml-org/llama.cpp/releases/latest') as response:
        release=json.load(response)
    ending=f'-bin-win-{flavor}-x64.zip'
    asset=next((row for row in release.get('assets',[]) if row['name'].endswith(ending)),None)
    if not asset or not re.fullmatch(r'sha256:[0-9a-f]{64}',asset.get('digest','')):
        raise ValueError('官方版本没有可验证的所选安装包，请手动选择 llama-server。')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+',release['tag_name']):
        raise ValueError('官方引擎版本标识无效。')
    root=Path(directory).resolve()/'engines'
    root.mkdir(parents=True,exist_ok=True)
    destination=root/(release['tag_name']+'-'+flavor)
    if (destination/'llama-server.exe').is_file():
        return str(destination/'llama-server.exe')
    with tempfile.TemporaryDirectory(dir=root,prefix='download-') as temporary:
        temporary=Path(temporary)
        archive_path=temporary/'runtime.zip'
        with open_url(asset['browser_download_url'],timeout=60) as response,archive_path.open('wb') as output:
            shutil.copyfileobj(response,output)
        if hashlib.sha256(archive_path.read_bytes()).hexdigest()!=asset['digest'].split(':')[1]:
            raise ValueError('llama.cpp 引擎 SHA256 校验失败。')
        extracted=temporary/'files'
        extracted.mkdir()
        with ZipFile(archive_path) as archive:
            for info in archive.infolist():
                path=PurePosixPath(info.filename)
                if path.is_absolute() or '..' in path.parts or ':' in info.filename or '\\' in info.filename or (info.external_attr>>16)&0o170000==0o120000:
                    raise ValueError('引擎压缩包包含不安全的路径。')
                if info.is_dir(): continue
                target=(extracted/Path(*path.parts)).resolve()
                if not target.is_relative_to(extracted.resolve()):
                    raise ValueError('引擎压缩包路径无效。')
                target.parent.mkdir(parents=True,exist_ok=True)
                with archive.open(info) as source,target.open('wb') as output:
                    shutil.copyfileobj(source,output)
        servers=list(extracted.rglob('llama-server.exe'))
        if len(servers)!=1:
            raise ValueError('安装包未包含唯一的 llama-server.exe。')
        installed=temporary/'installed'
        installed.mkdir()
        for path in servers[0].parent.iterdir():
            if path.is_file() and path.suffix.lower() in {'.dll','.exe','.txt','.md','.json'}:
                shutil.copy2(path,installed/path.name)
        (installed/'SOURCE.json').write_text(json.dumps({'repository':'ggml-org/llama.cpp',
            'version':release['tag_name'],'asset':asset['name'],'sha256':asset['digest']},indent=2))
        if destination.exists():
            raise ValueError('引擎目录已存在但未完成安装，请手动选择有效引擎或使用其他目录。')
        os.replace(installed,destination)
    return str(destination/'llama-server.exe')
