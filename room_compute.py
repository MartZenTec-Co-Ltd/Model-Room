"""Select only devices exposed by the chosen llama-server, on Windows and Unix."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
from room_core import ReplyError
from room_platform import child_environment

MODES = ('auto','cpu','gpu','manual')
DEVICE = re.compile(r'[A-Za-z][A-Za-z0-9_.:-]{0,63}')


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    total: int = 0
    free: int = 0

    def label(self):
        return f'{self.id} · {self.name}' + (f' · {self.total} MiB' if self.total else '')


def parse_devices(output):
    devices = {}
    # llama.cpp reports CUDA0, ROCm0, Vulkan0, SYCL0, etc. Preserve the exact backend ID.
    for line in output.splitlines():
        match = re.fullmatch(r'\s*([A-Za-z][\w.:-]{0,63}):\s+(.+?)\s*',line)
        if not match: continue
        key,desc = match.groups()
        if not DEVICE.fullmatch(key) or not re.fullmatch(r'(?:CUDA|ROCm|HIP|Vulkan|SYCL|Metal|OpenCL|MUSA|CANN|BLASGPU)\d*',key,re.I):
            continue
        mem = re.search(r'\s*\((\d+) MiB,\s*(\d+) MiB free\)\s*$',desc,re.I)
        name = desc[:mem.start()].strip() if mem else desc
        if not name or re.search(r'llvmpipe|lavapipe|swiftshader|software rasterizer|microsoft basic render',name,re.I):
            continue
        devices[key]=Device(key,name[:120],int(mem[1]) if mem else 0,int(mem[2]) if mem else 0)
    return tuple(devices.values())


def preferred(devices):
    def rank(d):
        discrete = bool(re.search(r'\b(?:GeForce|RTX|GTX|Quadro|Radeon(?: Pro)? RX|Instinct|Tesla|Arc\s+[AB]\d+)\b',d.name,re.I))
        integrated = bool(re.search(r'Radeon(?:\(TM\))?\s+(?:\d+\w*\s+)?Graphics|UHD Graphics|Iris|integrated',d.name,re.I))
        native = d.id.lower().startswith(('cuda','rocm','hip'))
        return (not d.total or d.free>256, not integrated, discrete, native, d.free, d.total)
    return max(devices,key=rank,default=None)


def probe(engine):
    path=Path(engine).expanduser().resolve(strict=True)
    def run(flag):
        result=subprocess.run([str(path),flag],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',timeout=12,cwd=path.parent,
            env=child_environment(),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return result.stdout if result.returncode==0 else ''
    help_text=run('--help')
    devices=parse_devices(run('--list-devices')) if '--list-devices' in help_text else ()
    return help_text,devices


def choose(model, help_text, devices):
    if model.compute not in MODES:
        raise ReplyError('未知计算模式。')
    flags=['--verbosity','4'] if '--verbosity' in help_text else []
    if model.compute=='cpu' or (model.compute=='auto' and not devices):
        if '--device' in help_text and re.search(r'--device [^\n]*\bnone\b',help_text):
            flags+=['--device','none']
        for opt in ('--no-kv-offload','--no-op-offload'):
            if opt in help_text: flags.append(opt)
        return flags+['--gpu-layers','0'],None
    if not devices or '--device' not in help_text:
        raise ReplyError('当前引擎未找到可用 GPU，请检查驱动及 llama-server 后端，或选择 CPU。')
    device=preferred(devices)
    if model.compute!='auto' and model.device:
        device=next((d for d in devices if d.id==model.device),None)
        if not device:
            raise ReplyError('所选 GPU 不可用，请重新检测显卡。')
    if model.compute=='manual':
        layers=str(model.gpu_layers)
    elif re.search(r'--gpu-layers\b.{0,250}?\bauto\b',help_text,re.S):
        layers='auto'
    else:
        # Older releases have no automatic fit. Respect explicit layer counts in manual mode.
        layers='-1'
    return flags+['--device',device.id,'--gpu-layers',layers],device


def offload_stats(path):
    """Read only startup statistics. Listing an adapter alone does not prove offload."""
    try:
        with path.open('rb') as stream:
            body=stream.read(2*1024*1024).decode('utf-8','replace')
    except OSError:
        return None
    rows=re.findall(r'offloaded\s+(\d+)\s*/\s*(\d+)\s+layers to GPU',body,re.I)
    if not rows: return None
    return tuple(map(int,rows[-1]))


def status(row):
    if not row or row.get('state')!='running': return ''
    d=row.get('device')
    stats=row.get('offload')
    if not d or (stats and not stats[0]):
        return 'CPU' + (' · GPU → CPU' if row.get('fallback') else '')
    if not stats:
        return d.label()+' · GPU ?'
    used,total=stats
    prefix='GPU' if used==total else 'CPU + GPU'
    return f'{prefix} · {d.id} · {d.name} · {used}/{total}'
