"""Windows standard Win32 controls scoped to a user-selected top-level window."""
import ctypes,os
from ctypes import wintypes

if os.name=='nt':
    user=ctypes.WinDLL('user32',use_last_error=True)
    user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowTextLengthW.argtypes=[wintypes.HWND]; user.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    user.GetClassNameW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    user.IsWindow.argtypes=[wintypes.HWND]; user.IsWindowVisible.argtypes=[wintypes.HWND]
    user.IsWindowEnabled.argtypes=[wintypes.HWND]; user.IsChild.argtypes=[wintypes.HWND,wintypes.HWND]
    user.GetWindowLongW.argtypes=[wintypes.HWND,ctypes.c_int]
    user.SendMessageTimeoutW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM,wintypes.UINT,wintypes.UINT,ctypes.POINTER(ctypes.c_size_t)]
    CALLBACK=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    user.EnumWindows.argtypes=[CALLBACK,wintypes.LPARAM]; user.EnumChildWindows.argtypes=[wintypes.HWND,CALLBACK,wintypes.LPARAM]
BLOCKED={'credential dialog xaml host','#32770','windows.security.credentials.ui.credentialdialogxamlhost','applicationframewindow'}

def kind(name):
    value=name.casefold()
    if value in {'button','edit','static'}: return value
    if value.startswith('windowsforms10.'):
        candidate=value.split('.')[1]
        if candidate in {'button','edit','static'}: return candidate
    return ''

def identity(handle):
    if os.name!='nt' or not user.IsWindow(handle) or not user.IsWindowVisible(handle): raise ValueError('目标窗口已关闭或不可见。')
    pid=wintypes.DWORD(); user.GetWindowThreadProcessId(handle,ctypes.byref(pid))
    n=min(user.GetWindowTextLengthW(handle),500); buf=ctypes.create_unicode_buffer(n+1); user.GetWindowTextW(handle,buf,len(buf))
    cls=ctypes.create_unicode_buffer(256); user.GetClassNameW(handle,cls,len(cls))
    return {'handle':int(handle),'pid':pid.value,'title':buf.value,'class':cls.value}

def windows():
    if os.name!='nt': return []
    rows=[]
    @CALLBACK
    def collect(handle,_):
        try:
            row=identity(handle)
            if row['title'] and row['class'].casefold() not in BLOCKED and row['pid']!=os.getpid(): rows.append(row)
        except ValueError: pass
        return True
    user.EnumWindows(collect,0); return rows[:100]

def verify(target):
    current=identity(target['handle'])
    if current!=target or current['class'].casefold() in BLOCKED or current['pid']==os.getpid(): raise ValueError('目标窗口身份改变，请由本机用户重新选择。')
    return current

def controls(target):
    verify(target); rows=[]
    @CALLBACK
    def collect(handle,_):
        if len(rows)>=100 or not user.IsWindowVisible(handle): return True
        cls=ctypes.create_unicode_buffer(256); user.GetClassNameW(handle,cls,len(cls)); name=cls.value
        style=user.GetWindowLongW(handle,-16)
        k=kind(name)
        if k=='edit' and style & 0x20: return True
        if not k: return True
        n=min(user.GetWindowTextLengthW(handle),500); buf=ctypes.create_unicode_buffer(n+1)
        if k!='edit': user.GetWindowTextW(handle,buf,len(buf))
        rows.append({'handle':int(handle),'class':name,'label':buf.value,'enabled':bool(user.IsWindowEnabled(handle))})
        return True
    user.EnumChildWindows(target['handle'],collect,0); return rows

def inspect(target): return {'window':verify(target),'controls':controls(target),'note':'仅列出标准控件；编辑框内容和密码未读取。'}

def control(target,handle,expected_class,expected_label):
    verify(target)
    if not user.IsChild(target['handle'],handle): raise ValueError('控件不属于所选窗口。')
    matches=[r for r in controls(target) if r['handle']==handle and r['class']==expected_class and r['label']==expected_label and r['enabled']]
    if len(matches)!=1: raise ValueError('控件状态已改变，请重新检查。')
    return matches[0]

def act(target,args):
    row=control(target,args['control'],args['class'],args.get('label',''))
    action=args['action']; result=ctypes.c_size_t()
    if action=='click' and kind(row['class'])=='button': msg=0x00F5; value=0; buffer=None
    elif action=='set_text' and kind(row['class'])=='edit':
        msg=0x000C; buffer=ctypes.create_unicode_buffer(args['text']); value=ctypes.cast(buffer,ctypes.c_void_p).value
    else: raise ValueError('此控件不支持所选操作。')
    if not user.SendMessageTimeoutW(row['handle'],msg,0,value,0x0002,3000,ctypes.byref(result)): raise ValueError('目标程序没有响应或拒绝了操作。')
    if action=='set_text' and not result.value: raise ValueError('目标程序未接受文字。')
    return {'action':action,'window':target['title'],'control':row['class'],'delivered':True,'note':'消息已送达；目标应用的实际业务结果需另行检查。'}
