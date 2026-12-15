import collections
import ctypes
from ctypes import wintypes
from PIL import Image

# Ensure Per-Monitor DPI Awareness V2 so coordinates & sprites are native pixel-crisp
try:
    # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32

# 64-bit safe pointer/handle integer types
LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

# Window Styles
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TRANSPARENT = 0x00000020

# ShowWindow / SetWindowPos constants
SW_SHOWNOACTIVATE = 4
SW_HIDE = 0
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

# Messages
WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_MOUSEACTIVATE = 0x0021
WM_SETCURSOR = 0x0020
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_COMMAND = 0x0111
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20

MA_NOACTIVATE = 3
CS_DBLCLKS = 0x0008
IDC_HAND = 32649

# UpdateLayeredWindow constants
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
DIB_RGB_COLORS = 0
BI_RGB = 0

# Menu flags
MF_STRING = 0x00000000
MF_CHECKED = 0x00000008
MF_SEPARATOR = 0x00000800
MF_POPUP = 0x00000010
MF_GRAYED = 0x00000001
TPM_RETURNCMD = 0x0100
TPM_RIGHTBUTTON = 0x0002
TPM_NONOTIFY = 0x0080

# System Metrics
SM_CXSCREEN = 0
SM_CYSCREEN = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
SPI_GETWORKAREA = 0x0030

# Tray constants
NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
    ]


# Explicit function prototypes for 64-bit safety
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.DefWindowProcW.restype = LRESULT

user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM

user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND

user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL

user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(POINT), ctypes.POINTER(SIZE),
    wintypes.HDC, ctypes.POINTER(POINT), wintypes.COLORREF,
    ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL

user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC

user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int

user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
user32.LoadCursorW.restype = wintypes.HANDLE

user32.SetCursor.argtypes = [wintypes.HANDLE]
user32.SetCursor.restype = wintypes.HANDLE

user32.SetCapture.argtypes = [wintypes.HWND]
user32.SetCapture.restype = wintypes.HWND

user32.ReleaseCapture.argtypes = []
user32.ReleaseCapture.restype = wintypes.BOOL

user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT]
user32.SystemParametersInfoW.restype = wintypes.BOOL

user32.CreatePopupMenu.argtypes = []
user32.CreatePopupMenu.restype = wintypes.HMENU

user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.AppendMenuW.restype = wintypes.BOOL

user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.DestroyMenu.restype = wintypes.BOOL

user32.TrackPopupMenu.argtypes = [
    wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, wintypes.HWND, wintypes.LPVOID,
]
user32.TrackPopupMenu.restype = wintypes.BOOL

user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL

user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.PostMessageW.restype = wintypes.BOOL

user32.CreateIconIndirect.argtypes = [ctypes.POINTER(ICONINFO)]
user32.CreateIconIndirect.restype = wintypes.HICON

user32.DestroyIcon.argtypes = [wintypes.HICON]
user32.DestroyIcon.restype = wintypes.BOOL

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC

gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL

gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP

gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT, wintypes.LPCVOID]
gdi32.CreateBitmap.restype = wintypes.HBITMAP

gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ

gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL


def get_cursor_pos() -> tuple[int, int]:
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def get_desktop_metrics() -> dict:
    """Return screen bounds, work area, and exact Windows taskbar top ledge Y."""
    screen_w = user32.GetSystemMetrics(SM_CXSCREEN)
    screen_h = user32.GetSystemMetrics(SM_CYSCREEN)
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN) or screen_w
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN) or screen_h

    wa = wintypes.RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(wa), 0)

    # Detect primary Windows taskbar rectangle
    tb_hwnd = user32.FindWindowW("Shell_TrayWnd", None)
    tb_rect = wintypes.RECT()
    has_tb = False
    if tb_hwnd and user32.GetWindowRect(tb_hwnd, ctypes.byref(tb_rect)):
        has_tb = (tb_rect.bottom > tb_rect.top) and (tb_rect.right > tb_rect.left)

    # Determine taskbar top surface Y where cats can perch & sleep!
    if has_tb and tb_rect.top >= screen_h // 2 and tb_rect.top < screen_h:
        # Standard bottom taskbar (Windows 10 / 11)
        taskbar_y = tb_rect.top
        taskbar_left = max(0, tb_rect.left)
        taskbar_right = min(screen_w, tb_rect.right)
    elif wa.bottom < screen_h and wa.bottom >= screen_h // 2:
        taskbar_y = wa.bottom
        taskbar_left = wa.left
        taskbar_right = wa.right
    else:
        # Auto-hidden or top/side taskbar: perch along bottom edge of primary monitor
        taskbar_y = screen_h - 4
        taskbar_left = 0
        taskbar_right = screen_w

    return {
        "screen_w": screen_w,
        "screen_h": screen_h,
        "virtual_left": vx,
        "virtual_top": vy,
        "virtual_right": vx + vw,
        "virtual_bottom": vy + vh,
        "work_left": wa.left,
        "work_top": wa.top,
        "work_right": wa.right,
        "work_bottom": wa.bottom,
        "taskbar_y": taskbar_y,
        "taskbar_left": taskbar_left,
        "taskbar_right": taskbar_right,
    }


_WINDOW_REGISTRY: dict[int, "LayeredCatWindow"] = {}
_CLASS_REGISTERED = False
_CLASS_NAME = "DesktopPetCatLayeredWnd"
_HAND_CURSOR = None


@WNDPROC
def _cat_wnd_proc(hwnd, msg, wparam, lparam):
    """
    Pure Win32 WndProc callback.
    IMPORTANT: Never invoke Tkinter methods or modal Win32 loops (TrackPopupMenu) directly inside
    this ctypes callback—doing so corrupts _tkinter's Tcl/GIL thread state! Instead, queue events
    onto `win.pending_events` and process them safely on the main Python tick loop.
    """
    win = _WINDOW_REGISTRY.get(int(hwnd) if hwnd else 0)
    if win is not None:
        if msg == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE if win.no_activate else 1
        if msg == WM_SETCURSOR:
            global _HAND_CURSOR
            if _HAND_CURSOR is None:
                _HAND_CURSOR = user32.LoadCursorW(None, ctypes.cast(IDC_HAND, wintypes.LPCWSTR))
            user32.SetCursor(_HAND_CURSOR)
            return 1
        if msg == WM_LBUTTONDOWN:
            gx, gy = get_cursor_pos()
            user32.SetCapture(hwnd)
            win.pending_events.append(("ldown", gx, gy))
            return 0
        if msg == WM_MOUSEMOVE:
            gx, gy = get_cursor_pos()
            # Coalesce consecutive move events so queue stays tiny
            if win.pending_events and win.pending_events[-1][0] == "move":
                win.pending_events[-1] = ("move", gx, gy)
            else:
                win.pending_events.append(("move", gx, gy))
            return 0
        if msg == WM_LBUTTONUP:
            gx, gy = get_cursor_pos()
            user32.ReleaseCapture()
            win.pending_events.append(("lup", gx, gy))
            return 0
        if msg == WM_LBUTTONDBLCLK:
            gx, gy = get_cursor_pos()
            win.pending_events.append(("dblclick", gx, gy))
            return 0
        if msg == WM_RBUTTONUP:
            gx, gy = get_cursor_pos()
            win.pending_events.append(("rclick", gx, gy))
            return 0
        if msg == WM_TRAYICON:
            event = lparam & 0xFFFF
            if event == WM_LBUTTONUP or event == WM_LBUTTONDBLCLK:
                win.pending_events.append(("tray_lclick", 0, 0))
            elif event == WM_RBUTTONUP:
                gx, gy = get_cursor_pos()
                win.pending_events.append(("tray_rclick", gx, gy))
            return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def _ensure_class_registered():
    global _CLASS_REGISTERED
    if _CLASS_REGISTERED:
        return
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.style = CS_DBLCLKS
    wc.lpfnWndProc = _cat_wnd_proc
    wc.cbClsExtra = 0
    wc.cbWndExtra = 0
    wc.hInstance = hinst
    wc.hIcon = None
    wc.hCursor = user32.LoadCursorW(None, ctypes.cast(IDC_HAND, wintypes.LPCWSTR))
    wc.hbrBackground = None
    wc.lpszMenuName = None
    wc.lpszClassName = _CLASS_NAME
    wc.hIconSm = None
    user32.RegisterClassExW(ctypes.byref(wc))
    _CLASS_REGISTERED = True


class LayeredCatWindow:
    """
    A borderless, topmost, per-pixel alpha Win32 window using UpdateLayeredWindow.
    Transparent pixels (alpha == 0) automatically pass clicks through to apps below!
    """

    def __init__(self, width: int, height: int, title: str = "DesktopCat", no_activate: bool = True):
        _ensure_class_registered()
        self.width = width
        self.height = height
        self.x = 200
        self.y = 200
        self.visible = False
        self.no_activate = no_activate
        self.pending_events: collections.deque = collections.deque()

        # Event callbacks (dispatched safely from main loop via process_events)
        self.on_mouse_down = None
        self.on_mouse_move = None
        self.on_mouse_up = None
        self.on_double_click = None
        self.on_right_click = None
        self.on_tray_left_click = None
        self.on_tray_right_click = None

        hinst = kernel32.GetModuleHandleW(None)
        ex_style = WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
        if no_activate:
            ex_style |= WS_EX_NOACTIVATE
        self.hwnd = user32.CreateWindowExW(
            ex_style,
            _CLASS_NAME,
            title,
            WS_POPUP,
            self.x,
            self.y,
            self.width,
            self.height,
            None,
            None,
            hinst,
            None,
        )
        _WINDOW_REGISTRY[int(self.hwnd)] = self

        # Allocate reusable GDI DIBSection for zero-flicker 60 FPS blits
        self.screen_dc = user32.GetDC(None)
        self.mem_dc = gdi32.CreateCompatibleDC(self.screen_dc)
        self.dib_bits = ctypes.c_void_p()
        self.hbitmap = None
        self.old_bmp = None
        self._alloc_dib(width, height)

        self._blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        self._src_pt = POINT(0, 0)

    def _alloc_dib(self, width: int, height: int):
        if self.old_bmp:
            gdi32.SelectObject(self.mem_dc, self.old_bmp)
            self.old_bmp = None
        if self.hbitmap:
            gdi32.DeleteObject(self.hbitmap)
            self.hbitmap = None

        self.width = width
        self.height = height
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height  # Top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        bmi.bmiHeader.biSizeImage = width * height * 4

        self.dib_bits = ctypes.c_void_p()
        self.hbitmap = gdi32.CreateDIBSection(
            self.mem_dc,
            ctypes.byref(bmi),
            DIB_RGB_COLORS,
            ctypes.byref(self.dib_bits),
            None,
            0,
        )
        self.old_bmp = gdi32.SelectObject(self.mem_dc, self.hbitmap)
        self.buf_size = width * height * 4

    def resize_canvas(self, width: int, height: int):
        if width != self.width or height != self.height:
            self._alloc_dib(width, height)

    def show(self):
        if not self.visible:
            user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
            self.visible = True
            self.raise_topmost()

    def hide(self):
        if self.visible:
            user32.ShowWindow(self.hwnd, SW_HIDE)
            self.visible = False

    def raise_topmost(self):
        """Re-assert HWND_TOPMOST above the Windows 11 taskbar without stealing focus."""
        if self.visible and self.hwnd:
            user32.SetWindowPos(
                self.hwnd,
                HWND_TOPMOST,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )

    def update_frame(self, premul_bgra_bytes: bytes, x: int, y: int, opacity: int = 255):
        """Blit premultiplied 32-bit BGRA frame at desktop coordinates (x, y)."""
        self.x = int(x)
        self.y = int(y)
        ctypes.memmove(self.dib_bits, premul_bgra_bytes, self.buf_size)
        dst_pt = POINT(self.x, self.y)
        wnd_size = SIZE(self.width, self.height)
        self._blend.SourceConstantAlpha = max(0, min(255, int(opacity)))
        user32.UpdateLayeredWindow(
            self.hwnd,
            self.screen_dc,
            ctypes.byref(dst_pt),
            ctypes.byref(wnd_size),
            self.mem_dc,
            ctypes.byref(self._src_pt),
            0,
            ctypes.byref(self._blend),
            ULW_ALPHA,
        )

    def process_events(self):
        """Drain queued Win32 input/tray events safely on the normal Python tick stack."""
        while self.pending_events:
            kind, gx, gy = self.pending_events.popleft()
            if kind == "ldown" and self.on_mouse_down:
                self.on_mouse_down(gx, gy)
            elif kind == "move" and self.on_mouse_move:
                self.on_mouse_move(gx, gy)
            elif kind == "lup" and self.on_mouse_up:
                self.on_mouse_up(gx, gy)
            elif kind == "dblclick" and self.on_double_click:
                self.on_double_click(gx, gy)
            elif kind == "rclick" and self.on_right_click:
                self.on_right_click(gx, gy)
            elif kind == "tray_lclick" and self.on_tray_left_click:
                self.on_tray_left_click()
            elif kind == "tray_rclick" and self.on_tray_right_click:
                self.on_tray_right_click(gx, gy)

    def destroy(self):
        self.hide()
        if self.old_bmp:
            gdi32.SelectObject(self.mem_dc, self.old_bmp)
            self.old_bmp = None
        if self.hbitmap:
            gdi32.DeleteObject(self.hbitmap)
            self.hbitmap = None
        if self.mem_dc:
            gdi32.DeleteDC(self.mem_dc)
            self.mem_dc = None
        if self.screen_dc:
            user32.ReleaseDC(None, self.screen_dc)
            self.screen_dc = None
        if self.hwnd:
            _WINDOW_REGISTRY.pop(int(self.hwnd), None)
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None


def pil_to_hicon(pil_rgba: Image.Image, size: int = 32) -> wintypes.HICON:
    """Convert a PIL RGBA image into a native Win32 HICON for the system tray."""
    im = pil_rgba.resize((size, size), Image.Resampling.LANCZOS).convert("RGBA")
    r, g, b, a = im.split()
    bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()

    hdc = user32.GetDC(None)
    mem_dc = gdi32.CreateCompatibleDC(hdc)
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = size
    bmi.bmiHeader.biHeight = -size
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = BI_RGB

    bits = ctypes.c_void_p()
    hbm_color = gdi32.CreateDIBSection(mem_dc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
    ctypes.memmove(bits, bgra, size * size * 4)
    hbm_mask = gdi32.CreateBitmap(size, size, 1, 1, None)

    ii = ICONINFO()
    ii.fIcon = True
    ii.xHotspot = 0
    ii.yHotspot = 0
    ii.hbmMask = hbm_mask
    ii.hbmColor = hbm_color
    hicon = user32.CreateIconIndirect(ctypes.byref(ii))

    gdi32.DeleteObject(hbm_color)
    gdi32.DeleteObject(hbm_mask)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(None, hdc)
    return hicon


class SystemTrayIcon:
    """Native Win32 System Tray icon attached to a message-only / hidden LayeredCatWindow."""

    def __init__(self, msg_window: LayeredCatWindow, pil_icon: Image.Image, tooltip: str = "Desktop Cat Sanctuary"):
        self.msg_window = msg_window
        self.hicon = pil_to_hicon(pil_icon, 32)
        self.nid = NOTIFYICONDATAW()
        self.nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        self.nid.hWnd = msg_window.hwnd
        self.nid.uID = 1
        self.nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        self.nid.uCallbackMessage = WM_TRAYICON
        self.nid.hIcon = self.hicon
        self.nid.szTip = tooltip[:127]
        self.added = bool(shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self.nid)))

    def process_events(self):
        """Drain queued Win32 input/tray events safely on the normal Python tick stack."""
        while self.pending_events:
            kind, gx, gy = self.pending_events.popleft()
            if kind == "ldown" and self.on_mouse_down:
                self.on_mouse_down(gx, gy)
            elif kind == "move" and self.on_mouse_move:
                self.on_mouse_move(gx, gy)
            elif kind == "lup" and self.on_mouse_up:
                self.on_mouse_up(gx, gy)
            elif kind == "dblclick" and self.on_double_click:
                self.on_double_click(gx, gy)
            elif kind == "rclick" and self.on_right_click:
                self.on_right_click(gx, gy)
            elif kind == "tray_lclick" and self.on_tray_left_click:
                self.on_tray_left_click()
            elif kind == "tray_rclick" and self.on_tray_right_click:
                self.on_tray_right_click(gx, gy)

    def destroy(self):
        if self.added:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self.nid))
            self.added = False
        if self.hicon:
            user32.DestroyIcon(self.hicon)
            self.hicon = None


def show_native_popup_menu(hwnd: wintypes.HWND, x: int, y: int, items: list) -> int:
    """
    Display a native Windows popup context menu at (x, y) and return the selected command ID (or 0).
    Each entry in `items` is one of:
      - ("separator",)
      - ("item", cmd_id, label, checked_bool, enabled_bool)
      - ("submenu", label, sub_items_list)
    """
    submenus = []

    def _build_menu(entries):
        hmenu = user32.CreatePopupMenu()
        submenus.append(hmenu)
        for entry in entries:
            kind = entry[0]
            if kind == "separator":
                user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
            elif kind == "item":
                _, cmd_id, label, checked, enabled = entry
                flags = MF_STRING
                if checked:
                    flags |= MF_CHECKED
                if not enabled:
                    flags |= MF_GRAYED
                user32.AppendMenuW(hmenu, flags, int(cmd_id), str(label))
            elif kind == "submenu":
                _, label, sub_entries = entry
                sub_h = _build_menu(sub_entries)
                user32.AppendMenuW(hmenu, MF_POPUP, ctypes.cast(sub_h, ctypes.c_void_p).value, str(label))
        return hmenu

    root_menu = _build_menu(items)
    user32.SetForegroundWindow(hwnd)
    cmd = user32.TrackPopupMenu(
        root_menu,
        TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_NONOTIFY,
        int(x),
        int(y),
        0,
        hwnd,
        None,
    )
    user32.PostMessageW(hwnd, WM_NULL, 0, 0)
    user32.DestroyMenu(root_menu)
    return int(cmd)
