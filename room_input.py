"""One-shot UI Automation calls. No clipboard, password entry or arbitrary key sequences."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unicodedata

from room_desktop import verify
from room_locale import tr

_ERRORS={
    'window':'窗口已变化或最小化，请重新选择。',
    'field':'输入框已变化，请重新检测。',
    'focus':'焦点不在所选输入框，已停止。请检查草稿。',
    'keys':'请松开组合键并检查草稿。',
    'draft':'输入框已有草稿。请先保存或清空。',
    'length':'请输入 1–16000 个 UTF-16 单元的文字。',
    'partial':'未能验证完整内容。请检查目标窗口，未自动重试。',
    'provider':'窗口未提供可用的辅助功能接口。请尝试人工交接。',
}
_BUILD=threading.Lock()
_temp=None


def helper():
    """EXE ships with the helper. Source runs compile into a private session directory."""
    global _temp
    if os.name!='nt': raise ValueError('Windows only')
    dll=Path(__file__).with_name('ModelRoomInput.exe')
    if dll.is_file() and not Path(__file__).with_name('DesktopInput.cs').exists(): return dll
    with _BUILD:
        if _temp is None: _temp=tempfile.TemporaryDirectory(prefix='RoomInput-')
        dll=Path(_temp.name)/'ModelRoomInput.exe'
        if dll.is_file(): return dll
        root=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319'
        libs=['UIAutomationClient','UIAutomationTypes','WindowsBase']
        cmd=[str(root/'csc.exe'),'/nologo','/target:exe','/platform:x64','/optimize+',
             '/out:'+str(dll),'/reference:System.Web.Extensions.dll',
             *['/reference:'+str(root/'WPF'/(lib+'.dll')) for lib in libs],
             str(Path(__file__).with_name('DesktopInput.cs'))]
        p=subprocess.run(cmd,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=35)
        if p.returncode: raise ValueError('DesktopInput.cs '+p.stdout.decode(errors='replace')[:800])
        return dll


def normalize(text):
    if not isinstance(text,str): raise ValueError(tr(_ERRORS['length']))
    # A newline or tab must never send a partial chat or move focus.
    text=' '.join(s.strip() for s in text.replace('\t',' ').splitlines() if s.strip())
    if not text or len(text.encode('utf-16-le'))>32000 or any(unicodedata.category(c)=='Cc' for c in text):
        raise ValueError(tr(_ERRORS['length']))
    return text


def invoke(target,action='scan',field='',message='',stopped=None):
    if action not in ('scan','fill','enter','ctrl_enter'): raise ValueError('Invalid desktop action')
    if action!='scan':
        if not field or message!=normalize(message): raise ValueError(tr(_ERRORS['field']))
    exe=helper()
    verify(target)
    body=json.dumps(dict(handle=target['handle'],pid=target['pid'],title=target['title'],
                         field=field,message=message,action=action)).encode()+b'\n'
    if stopped and stopped.is_set(): raise ValueError(tr('任务已停止'))
    with subprocess.Popen([str(exe)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW) as child:
        try:
            if action!='scan':
                ctypes.windll.user32.AllowSetForegroundWindow(child.pid)
            for i in range(160):
                if stopped and stopped.is_set(): raise ValueError(tr('任务已停止'))
                try:
                    output,_=child.communicate(body if i==0 else None,timeout=.15)
                    break
                except subprocess.TimeoutExpired: continue
            else: raise ValueError(tr(_ERRORS['partial']))
        finally:
            if child.poll() is None: child.kill()
    try: result=json.loads(output)
    except ValueError: raise ValueError(tr(_ERRORS['provider'])) from None
    if not result.get('ok'): raise ValueError(tr(_ERRORS.get(result.get('error'),_ERRORS['provider'])))
    return result


def fields(target):
    # Position and dimensions only. Never return the current draft or control names.
    rows=invoke(target)['fields']
    return sorted(rows,key=lambda x:(-x['y'],-x['w']))


def process_path(pid):
    if os.name!='nt': return ''
    dll=ctypes.WinDLL('kernel32')
    dll.OpenProcess.restype=ctypes.c_void_p
    h=ctypes.c_void_p(dll.OpenProcess(0x1000,False,pid))
    if not h: return ''
    try:
        buf=ctypes.create_unicode_buffer(32768)
        size=ctypes.c_ulong(len(buf))
        if dll.QueryFullProcessImageNameW(h,0,buf,ctypes.byref(size)): return buf.value
        return ''
    finally: dll.CloseHandle(h)


def candidates(path=''):
    from room_desktop import windows
    wanted=os.path.normcase(os.path.realpath(path)) if path else ''
    result=[]
    for row in windows():
        program=process_path(row['pid'])
        if not program: continue
        if wanted and os.path.normcase(os.path.realpath(program))!=wanted: continue
        result.append((row,Path(program).name))
    return result
