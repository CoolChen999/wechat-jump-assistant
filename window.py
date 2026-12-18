"""Window adapter for the PC WeChat mini game. No global mouse or keyboard events."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
from dataclasses import dataclass
from contextlib import contextmanager
from functools import wraps
import os
from threading import Thread, Event
import time
import numpy as np
from locator import View, locate_views, marker, score, start_button, scene

user = c.WinDLL("user32",use_last_error=True)
gdi = c.WinDLL("gdi32",use_last_error=True)
kernel = c.WinDLL("kernel32",use_last_error=True)
H = w.HANDLE
I = c.c_int
P = c.c_void_p
CALLBACK = c.WINFUNCTYPE(I, H, w.LPARAM)

def api(lib, name, result, *args):
    func = getattr(lib, name)
    func.argtypes, func.restype = args, result
    return func

enum = api(user,'EnumWindows',I,CALLBACK,w.LPARAM)
children = api(user,'EnumChildWindows',I,H,CALLBACK,w.LPARAM)
gettitle = api(user,'GetWindowTextW',I,H,w.LPWSTR,I)
getclass = api(user,'GetClassNameW',I,H,w.LPWSTR,I)
getpid = api(user,'GetWindowThreadProcessId',w.DWORD,H,P)
openprocess = api(kernel,'OpenProcess',H,w.DWORD,I,w.DWORD)
closehandle = api(kernel,'CloseHandle',I,H)
getpath = api(kernel,'QueryFullProcessImageNameW',I,H,w.DWORD,w.LPWSTR,P)
visible = api(user,'IsWindowVisible',I,H)
iconic = api(user,'IsIconic',I,H)
rect = api(user,'GetClientRect',I,H,P)
origin = api(user,'ClientToScreen',I,H,P)
convert = api(user,'ScreenToClient',I,H,P)
getdc = api(user,'GetDC',H,H)
release = api(user,'ReleaseDC',I,H,H)
dcnew = api(gdi,'CreateCompatibleDC',H,H)
bitmapnew = api(gdi,'CreateDIBSection',H,H,P,w.UINT,P,H,w.DWORD)
select = api(gdi,'SelectObject',H,H,H)
deldc = api(gdi,'DeleteDC',I,H)
delobj = api(gdi,'DeleteObject',I,H)
render = api(user,'PrintWindow',I,H,H,w.UINT)
post = api(user,'PostMessageW',I,H,w.UINT,w.WPARAM,w.LPARAM)
getkey = api(user,'GetAsyncKeyState',c.c_short,I)
child_at=api(user,'ChildWindowFromPointEx',H,H,w.POINT,w.UINT)
window_at=api(user,'WindowFromPoint',H,w.POINT)
get_cursor=api(user,'GetCursorPos',I,P)
ancestor=api(user,'GetAncestor',H,H,w.UINT)
hung=api(user,'IsHungAppWindow',I,H)
cloaked=api(c.WinDLL('dwmapi'),'DwmGetWindowAttribute',c.c_long,H,w.DWORD,P,w.DWORD)
window_dpi=api(user,'GetWindowDpiAwarenessContext',H,H)
set_dpi=api(user,'SetThreadDpiAwarenessContext',H,H)

@contextmanager
def coordinates(h):
    # PrintWindow and WM_LBUTTON* use the target application's coordinate space.
    ctx=window_dpi(h)
    old=set_dpi(ctx) if ctx else None
    try:
        yield
    finally:
        if old:
            set_dpi(old)

def target_coordinates(method):
    @wraps(method)
    def wrapped(self,*args,**kwargs):
        with coordinates(self.h):
            return method(self,*args,**kwargs)
    return wrapped
register_key = api(user,'RegisterHotKey',I,H,I,w.UINT,w.UINT)
unregister_key = api(user,'UnregisterHotKey',I,H,I)
peek_message = api(user,'PeekMessageW',I,P,H,w.UINT,w.UINT,w.UINT)

class PauseKey:
    """Listen for F8 only during a run. Brief presses are queued even during a jump."""
    def __init__(self,stop):
        self.stop=stop
        self.done=Event()
        self.thread=Thread(target=self.listen,daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self,*args):
        self.done.set()
        self.thread.join()

    def listen(self):
        message=w.MSG()
        if not register_key(None,1,0x4000,0x77):
            return  # The GUI key binding and keyboard polling remain active.
        try:
            while not self.done.wait(.015) and not self.stop.is_set():
                if peek_message(c.byref(message),None,0x312,0x312,1):
                    self.stop.set()
                    break
        finally:
            unregister_key(None,1)
try:
    api(user,'SetProcessDpiAwarenessContext',I,H)(-4)
except AttributeError:
    user.SetProcessDPIAware()

def name(h, func=gettitle):
    buf = c.create_unicode_buffer(256)
    func(h,buf,256)
    return buf.value

def pid(h):
    val = w.DWORD()
    getpid(h,c.byref(val))
    return val.value

def executable(h):
    ph = openprocess(0x1000,0,pid(h))
    if not ph:
        return ''
    try:
        buf = c.create_unicode_buffer(2048)
        sz = w.DWORD(len(buf))
        return Path(buf.value).name.lower() if getpath(ph,0,buf,c.byref(sz)) else ''
    finally:
        closehandle(ph)

def windows(h=None):
    result = []
    cb = CALLBACK(lambda child,_: result.append(child) or 1)
    if h:
        children(h,cb,0)
    else:
        enum(cb,0)
    return [i for i in result if visible(i)]

def size(h):
    r = w.RECT()
    if not rect(h,c.byref(r)):
        raise RuntimeError("游戏窗口已关闭")
    return r.right,r.bottom

def locate(h):
    pt=w.POINT()
    origin(h,c.byref(pt))
    return pt.x,pt.y

def capture(h):
    width,height = size(h)
    if not (200<=width and 340<=height and width*height<=36000000) or iconic(h):
        raise RuntimeError("请还原窗口，确保游戏画面完整可见")
    dc = getdc(h)
    buf = dcnew(dc)
    bits = P()
    info = (c.c_int32*11)(40,width,-height,1 | (32<<16))
    bmp = bitmapnew(dc,c.byref(info),0,c.byref(bits),None,0)
    old = select(buf,bmp)
    try:
        if not bmp or not bits or not render(h,buf,3):
            raise RuntimeError("无法读取窗口画面")
        gdi.GdiFlush()
        data = (c.c_uint8*(height*width*4)).from_address(bits.value)
        return np.ctypeslib.as_array(data).reshape(height,width,4)[:,:,:3].copy()
    finally:
        select(buf,old)
        delobj(bmp)
        deldc(buf)
        release(h,dc)

@dataclass(frozen=True)
class Target:
    h: int
    owner: int
    dim: tuple
    view: View
    value: object
    title: str
    app: str

    @property
    def label(self):
        title=self.title or self.app or '无标题'
        details=f'{self.value} 分' if isinstance(self.value,int) else self.value
        return f'{title[:18]}  ·  {self.view.width} × {self.view.height}  ·  {details}'

def under_pointer():
    point=w.POINT()
    if not get_cursor(c.byref(point)):
        return None
    h=ancestor(window_at(point),2)
    if not h:
        return None
    with coordinates(h):
        if not get_cursor(c.byref(point)) or not convert(h,c.byref(point)):
            return None
        return h,(point.x,point.y)

def eligible(h):
    if not visible(h) or iconic(h) or pid(h)==os.getpid() or hung(h):
        return False
    if name(h,getclass) in ('Progman','WorkerW','Shell_TrayWnd','Shell_SecondaryTrayWnd',
                            'tooltips_class32','Windows.UI.Core.CoreWindow','Credential Dialog Xaml Host'):
        return False
    flag=w.DWORD()
    if cloaked(h,14,c.byref(flag),c.sizeof(flag))==0 and flag.value:
        return False
    width,height=size(h)
    return 205<=width and 340<=height and width*height<=36000000

def discover(stop=None,pointed=None):
    """Read visible windows locally. Discard all pixels outside recognized game regions."""
    results=[]
    for h in ([pointed[0]] if pointed else windows()):
        if stop is not None and stop.is_set():
            break
        try:
            if not eligible(h):
                continue
            owner=pid(h)
            app=executable(h)
            if app in {'lockapp.exe','credentialuibroker.exe','logonui.exe','consent.exe',
                       'systemsettings.exe','shellexperiencehost.exe','searchhost.exe',
                       'startmenuexperiencehost.exe','securityhealthsystray.exe'}:
                continue
            with coordinates(h):
                raw=capture(h)
                dim=(raw.shape[1],raw.shape[0])
                matches=locate_views(raw)
                del raw
                if owner!=pid(h) or size(h)!=dim:
                    continue
            for view,value in matches:
                if pointed:
                    x,y=pointed[1]
                    if not (view.x<=x<view.x+view.width and view.y<=y<view.y+view.height):
                        continue
                results.append(Target(h,owner,dim,view,value,name(h),app))
        except (RuntimeError,OSError,ValueError):
            continue
    return results

def receiver(root,x,y,app):
    # WeChat routes game input through the top-level host. Other programs
    # can host the canvas in an actual child control (e.g. a mirror viewer).
    if app in ('wechatappex.exe','wechatapp.exe','weixin.exe','wechat.exe'):
        return root
    h=root
    p=w.POINT(x,y)
    origin(root,c.byref(p))
    for _ in range(12):
        pt=w.POINT(p.x,p.y)
        if not convert(h,c.byref(pt)):
            break
        child=child_at(h,pt,7)
        if not child or child==h or ancestor(child,2)!=root:
            break
        if name(child,getclass) in ('Intermediate D3D Window','Chrome_RenderWidgetHostHWND'):
            break
        h=child
    return h

class Game:
    def __init__(self,target=None):
        if target is None:
            targets=discover()
            if len(targets)!=1:
                raise RuntimeError('未找到游戏画面，请进入单人局后重新识别' if not targets else
                                   '发现多个游戏画面，请在助手中选择一个')
            target=targets[0]
        self.target=target
        self.h=target.h
        self.pid=target.owner
        self.dim=target.dim
        self.view=target.view
        self.authorized=None
        self.relocate_pending=False
        self.last_frame_error=''
        self.check()

    def check(self):
        if (not visible(self.h) or iconic(self.h) or pid(self.h)!=self.pid or hung(self.h)):
            raise RuntimeError("目标窗口不可用，请还原后重新识别")
        return size(self.h)

    @target_coordinates
    def frame(self):
        self.authorized=None
        self.check()
        raw=capture(self.h)
        dim=(raw.shape[1],raw.shape[0])
        f=None
        if dim==self.dim and self.view.fits(raw) and not self.relocate_pending:
            crop=self.view.frame(raw)
            # Some clients hide the bottom target icon during the first board.
            # A known window can also be verified by score, piece and platform.
            if ((marker(crop) and score(crop) is not None) or start_button(crop)
                    or isinstance(scene(crop),int)):
                f=crop
        if f is None:
            matches=locate_views(raw,require_marker=False)
            if len(matches)>1:
                raise RuntimeError("窗口内有多个游戏区域，请重新指定")
            if not matches:
                # During transitions, return no user content, and authorize no press.
                self.last_frame_error='暂未识别到计分画面，游戏可能仍在加载或画面被遮挡'
                return np.zeros((1242,661,3),dtype=np.uint8)
            self.view=matches[0][0]
            self.dim=dim
            f=self.view.frame(raw)
        if score(f) is not None:
            self.relocate_pending=False
        self.last_frame_error=''
        self.authorized=(score(f),start_button(f))
        return f

    @target_coordinates
    def hold(self,ms,x=.29,y=.77):
        if not 10<=ms<=1600:
            raise ValueError("蓄力时间超出范围")
        if self.authorized is None or self.check()!=self.dim:
            raise RuntimeError("窗口大小变化，请等待画面稳定后继续")
        prior=self.authorized
        self.authorized=None
        # A switched tab, stale selection or moved embedded canvas must not
        # turn a cached board coordinate into a click on unrelated content.
        raw=capture(self.h)
        if raw.shape[:2]!=self.dim[::-1] or not self.view.fits(raw):
            raise RuntimeError("窗口布局已变化，请重新识别")
        fresh=self.view.frame(raw)
        if prior[1] is not None:
            if (start_button(fresh)!=prior[1] or ms>100
                or abs(x*661-prior[1][0])>2 or abs(y*1242-prior[1][1])>2):
                raise RuntimeError("游戏菜单变化，已取消点击")
        elif (prior[0] is None or score(fresh)!=prior[0]
              or not (marker(fresh) or scene(fresh)==prior[0])):
            raise RuntimeError("计分画面变化，已取消本次按压")
        px,py=self.view.point(x,y)
        dst=receiver(self.h,px,py,self.target.app)
        point=w.POINT(px,py)
        if not origin(self.h,c.byref(point)) or not convert(dst,c.byref(point)):
            raise RuntimeError("游戏窗口坐标已变化")
        width,height=size(dst)
        if not (0<=point.x<width and 0<=point.y<height and self.check()==self.dim):
            raise RuntimeError("按压位置已变化")
        pos=(point.y<<16)|point.x
        if not post(dst,0x201,1,pos):
            raise RuntimeError("窗口未接受后台按压")
        start=time.perf_counter()
        end=start+ms/1000
        try:
            time.sleep(max(0,(ms-3)/1000))
            while time.perf_counter()<end:
                pass
        finally:
            if not post(dst,0x202,0,pos):
                raise RuntimeError("游戏窗口未响应松开指令")
        if prior[1] is not None:
            # The menu's measured crop can differ from the in-game canvas.
            self.relocate_pending=True
        return (time.perf_counter()-start)*1000
