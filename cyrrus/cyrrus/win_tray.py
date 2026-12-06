"""Windows system tray icon implemented with standard-library ctypes.

Win32 and Registry calls live behind thin backend classes so menu logic and
Start-with-Windows registry toggling can be tested with fakes on any platform.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional

log = logging.getLogger(__name__)

RUN_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "Cyrrus"


@dataclass(frozen=True)
class TrayMenuItem:
    cmd_id: int
    label: str
    checked: bool = False


def default_launch_command() -> str:
    """Return the command line stored in HKCU\\...\\Run for autostart."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return f'"{sys.executable}" -m cyrrus app'


class WinRegistryBackend:
    """Thin wrapper around winreg for HKCU\\...\\Run."""

    def get_value(self, subkey: str, name: str) -> Optional[str]:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_READ) as key:
                value, _ = winreg.QueryValueEx(key, name)
                return str(value)
        except FileNotFoundError:
            return None
        except OSError:
            return None

    def set_value(self, subkey: str, name: str, value: str) -> None:
        import winreg

        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def delete_value(self, subkey: str, name: str) -> None:
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.DeleteValue(key, name)
        except FileNotFoundError:
            pass


class Win32TrayBackend:
    """Thin wrapper around Win32 Shell_NotifyIconW, popup menu, and clipboard."""

    WM_NULL = 0x0000
    WM_DESTROY = 0x0002
    WM_COMMAND = 0x0111
    WM_USER = 0x0400
    WM_TRAYICON = WM_USER + 1
    WM_LBUTTONDBLCLK = 0x0203
    WM_RBUTTONUP = 0x0205
    WM_CONTEXTMENU = 0x007B

    NIM_ADD = 0x00000000
    NIM_MODIFY = 0x00000001
    NIM_DELETE = 0x00000002
    NIF_MESSAGE = 0x00000001
    NIF_ICON = 0x00000002
    NIF_TIP = 0x00000004

    MF_STRING = 0x00000000
    MF_CHECKED = 0x00000008
    MF_UNCHECKED = 0x00000000
    TPM_RIGHTALIGN = 0x0008
    TPM_BOTTOMALIGN = 0x0020
    TPM_NONOTIFY = 0x0080
    TPM_RETURNCMD = 0x0100

    IMAGE_ICON = 1
    LR_LOADFROMFILE = 0x00000010
    LR_DEFAULTSIZE = 0x00000040
    IDI_APPLICATION = 32512
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    def __init__(self, tooltip: str = "Cyrrus", icon_path: Optional[Path] = None):
        self.tooltip = tooltip
        self.icon_path = Path(icon_path) if icon_path else None
        self._hwnd = None
        self._nid = None
        self._wndproc_ref = None
        self._controller: Optional["TrayController"] = None

    def copy_to_clipboard(self, text: str) -> bool:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]

        data = (text + "\0").encode("utf-16-le")
        hmem = kernel32.GlobalAlloc(self.GMEM_MOVEABLE, len(data))
        if not hmem:
            return False
        ptr = kernel32.GlobalLock(hmem)
        if not ptr:
            return False
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(hmem)

        if not user32.OpenClipboard(self._hwnd):
            return False
        try:
            user32.EmptyClipboard()
            user32.SetClipboardData(self.CF_UNICODETEXT, hmem)
            return True
        finally:
            user32.CloseClipboard()

    def stop(self) -> None:
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        if self._nid is not None:
            try:
                shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(self._nid))
            except Exception:  # noqa: BLE001
                pass
            self._nid = None
        if self._hwnd:
            user32.PostMessageW.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_size_t,
                ctypes.c_ssize_t,
            ]
            user32.PostMessageW(self._hwnd, self.WM_DESTROY, 0, 0)
            self._hwnd = None

    def run(self, controller: "TrayController") -> None:
        from ctypes import wintypes

        self._controller = controller
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        kernel32 = ctypes.windll.kernel32

        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(
            LRESULT,
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )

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
                ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD),
            ]

        user32.DefWindowProcW.restype = LRESULT
        user32.DefWindowProcW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.CreatePopupMenu.restype = wintypes.HMENU
        user32.AppendMenuW.argtypes = [
            wintypes.HMENU,
            wintypes.UINT,
            wintypes.UINT,
            wintypes.LPCWSTR,
        ]
        user32.TrackPopupMenu.argtypes = [
            wintypes.HMENU,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            ctypes.c_void_p,
        ]
        user32.DestroyMenu.argtypes = [wintypes.HMENU]
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        user32.RegisterClassExW.restype = wintypes.ATOM
        user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            wintypes.HMENU,
            wintypes.HINSTANCE,
            wintypes.LPVOID,
        ]
        user32.PostMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        shell32.Shell_NotifyIconW.argtypes = [
            wintypes.DWORD,
            ctypes.POINTER(NOTIFYICONDATAW),
        ]

        def _show_menu(hwnd):
            hmenu = user32.CreatePopupMenu()
            try:
                for item in controller.menu_items():
                    flags = self.MF_STRING | (
                        self.MF_CHECKED if item.checked else self.MF_UNCHECKED
                    )
                    user32.AppendMenuW(hmenu, flags, item.cmd_id, item.label)
                pt = wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                user32.SetForegroundWindow(hwnd)
                cmd = user32.TrackPopupMenu(
                    hmenu,
                    self.TPM_RIGHTALIGN | self.TPM_BOTTOMALIGN | self.TPM_RETURNCMD,
                    pt.x,
                    pt.y,
                    0,
                    hwnd,
                    None,
                )
                user32.PostMessageW(hwnd, self.WM_NULL, 0, 0)
                if cmd:
                    controller.handle_command(int(cmd))
            finally:
                user32.DestroyMenu(hmenu)

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == self.WM_TRAYICON:
                event = lparam & 0xFFFF
                if event == self.WM_LBUTTONDBLCLK:
                    controller.handle_command(controller.CMD_OPEN)
                    return 0
                if event in (self.WM_RBUTTONUP, self.WM_CONTEXTMENU):
                    _show_menu(hwnd)
                    return 0
            elif msg == self.WM_COMMAND:
                controller.handle_command(wparam & 0xFFFF)
                return 0
            elif msg == self.WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(wndproc)
        hinst = kernel32.GetModuleHandleW(None)
        class_name = "CyrrusTrayWindow"

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = class_name
        user32.RegisterClassExW(ctypes.byref(wc))

        user32.CreateWindowExW.restype = wintypes.HWND
        hwnd = user32.CreateWindowExW(
            0,
            class_name,
            "Cyrrus",
            0,
            0,
            0,
            0,
            0,
            None,
            None,
            hinst,
            None,
        )
        self._hwnd = hwnd

        hicon = None
        if self.icon_path and self.icon_path.exists():
            user32.LoadImageW.restype = wintypes.HICON
            user32.LoadImageW.argtypes = [
                wintypes.HINSTANCE,
                wintypes.LPCWSTR,
                wintypes.UINT,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.UINT,
            ]
            hicon = user32.LoadImageW(
                None,
                str(self.icon_path),
                self.IMAGE_ICON,
                0,
                0,
                self.LR_LOADFROMFILE | self.LR_DEFAULTSIZE,
            )
        if not hicon:
            user32.LoadIconW.restype = wintypes.HICON
            user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
            hicon = user32.LoadIconW(None, ctypes.c_void_p(self.IDI_APPLICATION))

        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = self.NIF_MESSAGE | self.NIF_ICON | self.NIF_TIP
        nid.uCallbackMessage = self.WM_TRAYICON
        nid.hIcon = hicon
        nid.szTip = self.tooltip[:127]
        shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid))
        self._nid = nid

        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self.stop()


class TrayController:
    """Menu state and command dispatch for the Cyrrus tray icon."""

    CMD_OPEN = 1001
    CMD_COPY = 1002
    CMD_AUTOSTART = 1003
    CMD_QUIT = 1004

    def __init__(
        self,
        url: str,
        on_quit: Callable[[], None],
        open_browser: Optional[Callable[[str], object]] = None,
        registry: Optional[object] = None,
        win32: Optional[object] = None,
        launch_command: Optional[str] = None,
    ):
        self.url = url
        self.on_quit = on_quit
        self.open_browser = open_browser or webbrowser.open
        self.registry = registry if registry is not None else WinRegistryBackend()
        self.win32 = win32 if win32 is not None else Win32TrayBackend(tooltip=f"Cyrrus ({url})")
        self.launch_command = launch_command or default_launch_command()

    def is_autostart_enabled(self) -> bool:
        return bool(self.registry.get_value(RUN_SUBKEY, RUN_VALUE_NAME))

    def toggle_autostart(self) -> bool:
        if self.is_autostart_enabled():
            self.registry.delete_value(RUN_SUBKEY, RUN_VALUE_NAME)
            return False
        self.registry.set_value(RUN_SUBKEY, RUN_VALUE_NAME, self.launch_command)
        return True

    def menu_items(self) -> List[TrayMenuItem]:
        return [
            TrayMenuItem(self.CMD_OPEN, "Open Cyrrus"),
            TrayMenuItem(self.CMD_COPY, "Copy address"),
            TrayMenuItem(
                self.CMD_AUTOSTART,
                "Start with Windows",
                checked=self.is_autostart_enabled(),
            ),
            TrayMenuItem(self.CMD_QUIT, "Quit"),
        ]

    def handle_command(self, cmd_id: int) -> None:
        if cmd_id == self.CMD_OPEN:
            self.open_browser(self.url)
        elif cmd_id == self.CMD_COPY:
            self.win32.copy_to_clipboard(self.url)
        elif cmd_id == self.CMD_AUTOSTART:
            self.toggle_autostart()
        elif cmd_id == self.CMD_QUIT:
            try:
                self.on_quit()
            finally:
                self.win32.stop()


def _default_icon_path() -> Optional[Path]:
    """Locate cyrrus.ico if bundled or present in packaging/windows."""
    candidates = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "cyrrus.ico")
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "cyrrus.ico")
    here = Path(__file__).resolve().parent.parent
    candidates.append(here / "packaging" / "windows" / "cyrrus.ico")
    for p in candidates:
        if p.exists():
            return p
    return None


def run_tray(
    url: str,
    on_quit: Optional[Callable[[], None]] = None,
    open_browser: Optional[Callable[[str], object]] = None,
    icon_path: Optional[Path] = None,
) -> None:
    """Create and run the Windows system tray message loop."""
    resolved_icon = icon_path or _default_icon_path()
    backend = Win32TrayBackend(tooltip=f"Cyrrus - {url}", icon_path=resolved_icon)
    controller = TrayController(
        url=url,
        on_quit=on_quit or (lambda: None),
        open_browser=open_browser,
        win32=backend,
    )
    backend.run(controller)
