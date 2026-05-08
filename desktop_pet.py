# -*- coding: utf-8 -*-
from __future__ import annotations

import ctypes
import math
import os
import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import win32api
import win32con
import win32gui
import win32process
from PIL import Image, ImageDraw, ImageFilter, ImageFont


APP_TITLE = "艾玛桌宠"
BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSET_DIR = BASE_DIR / "assets"
PET_IMAGE = ASSET_DIR / "aima_background_removed.png"
APP_ICON = ASSET_DIR / "aima-icon.ico"

WINDOW_WIDTH = 260
WINDOW_HEIGHT = 320
PET_HEIGHT = 306
ALPHA_HIT_THRESHOLD = 8
CLICK_DRAG_THRESHOLD = 6

TIMER_ID = 1
TIMER_MS = 16
BUBBLE_TIMER_ID = 2
BUBBLE_MS = 2800
TRAY_UID = 12
WM_TRAYICON = win32con.WM_USER + 20

MENU_WALKING = 1001
MENU_SPECIAL = 1002
MENU_SPECIAL_NOW = 1003
MENU_TOPMOST = 1004
MENU_HIDE = 1005
MENU_SHOW = 1006
MENU_EXIT = 1007
MENU_FOLLOW_MOUSE = 1008
MENU_EVENT_JUMP = 1010
MENU_EVENT_PATROL = 1011
MENU_EVENT_PUSH = 1012
MENU_EVENT_TUG = 1013
MENU_EVENT_SHAKE = 1014
MENU_EVENT_PEEK = 1015

BUBBLE_WIDTH = 230
BUBBLE_HEIGHT = 68

BROWSER_PROCESSES = {
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "vivaldi.exe",
}

CLICK_LINES = [
    "我在，刚刚是你叫我吗？",
    "右键菜单里可以选特殊事件。",
    "现在单击是说话，拖动才会移动。",
    "我会慢慢走，不闪现啦。",
    "试试让我推浏览器走。"
]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_byte),
        ("BlendFlags", ctypes.c_byte),
        ("SourceConstantAlpha", ctypes.c_byte),
        ("AlphaFormat", ctypes.c_byte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]


user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

AC_SRC_OVER = 0
AC_SRC_ALPHA = 1
ULW_ALPHA = 0x00000002
BI_RGB = 0
DIB_RGB_COLORS = 0


@dataclass
class BrowserWindow:
    hwnd: int
    left: int
    top: int
    right: int
    bottom: int
    width: int
    height: int
    title: str
    process: str


@dataclass
class Step:
    x: float
    y: float
    browser_hwnd: int | None = None
    browser_x: int | None = None
    browser_y: int | None = None


def signed_word(value: int) -> int:
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(value, high))


def get_work_area_near(x: int, y: int) -> tuple[int, int, int, int]:
    monitor = win32api.MonitorFromPoint((x, y), win32con.MONITOR_DEFAULTTONEAREST)
    return win32api.GetMonitorInfo(monitor)["Work"]


def get_process_name(hwnd: int) -> str:
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        handle = win32api.OpenProcess(
            win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ,
            False,
            pid,
        )
        try:
            path = win32process.GetModuleFileNameEx(handle, 0)
        finally:
            handle.Close()
        return os.path.basename(path).lower()
    except Exception:
        return ""


def get_browser_windows(exclude_hwnd: int | None = None) -> list[BrowserWindow]:
    windows: list[BrowserWindow] = []

    def callback(hwnd: int, _extra: object) -> bool:
        if hwnd == exclude_hwnd or not win32gui.IsWindowVisible(hwnd):
            return True
        process = get_process_name(hwnd)
        if process not in BROWSER_PROCESSES:
            return True
        try:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            title = win32gui.GetWindowText(hwnd)
        except Exception:
            return True
        width = right - left
        height = bottom - top
        if width < 320 or height < 220:
            return True
        windows.append(BrowserWindow(hwnd, left, top, right, bottom, width, height, title, process))
        return True

    win32gui.EnumWindows(callback, None)
    windows.sort(key=lambda w: w.width * w.height, reverse=True)
    return windows


def set_window_position(hwnd: int, x: int, y: int) -> None:
    try:
        win32gui.SetWindowPos(
            hwnd,
            0,
            x,
            y,
            0,
            0,
            win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE,
        )
    except Exception:
        pass


def image_to_premultiplied_bgra(image: Image.Image) -> bytes:
    rgba = bytearray(image.tobytes("raw", "RGBA"))
    for i in range(0, len(rgba), 4):
        alpha = rgba[i + 3]
        rgba[i] = (rgba[i] * alpha) // 255
        rgba[i + 1] = (rgba[i + 1] * alpha) // 255
        rgba[i + 2] = (rgba[i + 2] * alpha) // 255
        rgba[i], rgba[i + 2] = rgba[i + 2], rgba[i]
    return bytes(rgba)


class LayeredWindowRenderer:
    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height

    def render(self, hwnd: int, image: Image.Image, x: int, y: int) -> None:
        screen_dc = user32.GetDC(0)
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)
        bits = ctypes.c_void_p()
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = self.width
        bmi.bmiHeader.biHeight = -self.height
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB

        bitmap = gdi32.CreateDIBSection(screen_dc, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
        pixel_data = image_to_premultiplied_bgra(image)
        ctypes.memmove(bits, pixel_data, len(pixel_data))
        old_bitmap = gdi32.SelectObject(mem_dc, bitmap)

        src_point = POINT(0, 0)
        dst_point = POINT(int(x), int(y))
        size = SIZE(self.width, self.height)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(hwnd, screen_dc, ctypes.byref(dst_point), ctypes.byref(size), mem_dc, ctypes.byref(src_point), 0, ctypes.byref(blend), ULW_ALPHA)

        gdi32.SelectObject(mem_dc, old_bitmap)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(0, screen_dc)


class SpeechBubble:
    def __init__(self, owner: "DesktopPet") -> None:
        self.owner = owner
        self.renderer = LayeredWindowRenderer(BUBBLE_WIDTH, BUBBLE_HEIGHT)
        self.hwnd: int | None = None
        self.image: Image.Image | None = None
        self.visible = False
        self.x = 0
        self.y = 0
        self.register_class()
        self.create_window()

    def register_class(self) -> None:
        wndclass = win32gui.WNDCLASS()
        wndclass.hInstance = self.owner.hinst
        wndclass.lpszClassName = "NativeAimaSpeechBubble"
        wndclass.lpfnWndProc = self.wnd_proc
        wndclass.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
        try:
            win32gui.RegisterClass(wndclass)
        except win32gui.error:
            pass

    def create_window(self) -> None:
        self.hwnd = win32gui.CreateWindowEx(
            win32con.WS_EX_LAYERED | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_TRANSPARENT,
            "NativeAimaSpeechBubble",
            "",
            win32con.WS_POPUP,
            0,
            0,
            BUBBLE_WIDTH,
            BUBBLE_HEIGHT,
            0,
            0,
            self.owner.hinst,
            None,
        )

    def font(self) -> ImageFont.ImageFont:
        for name in ["msyh.ttc", "simhei.ttf", "simsun.ttc"]:
            try:
                return ImageFont.truetype(name, 15)
            except Exception:
                pass
        return ImageFont.load_default()

    def wrapped_lines(self, text: str, draw: ImageDraw.ImageDraw, font: ImageFont.ImageFont) -> list[str]:
        max_width = BUBBLE_WIDTH - 30
        lines: list[str] = []
        current = ""
        for char in text:
            test = current + char
            bbox = draw.textbbox((0, 0), test, font=font)
            if current and bbox[2] - bbox[0] > max_width:
                lines.append(current)
                current = char
            else:
                current = test
        if current:
            lines.append(current)
        return lines[:3]

    def show(self, text: str) -> None:
        if not self.hwnd:
            return
        image = Image.new("RGBA", (BUBBLE_WIDTH, BUBBLE_HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        font = self.font()
        body_bottom = BUBBLE_HEIGHT - 13
        tail_center = BUBBLE_WIDTH // 2
        draw.rounded_rectangle((4, 4, BUBBLE_WIDTH - 5, body_bottom), radius=10, fill=(255, 246, 250, 246), outline=(80, 48, 72, 235), width=2)
        draw.polygon([(tail_center - 8, body_bottom), (tail_center + 8, body_bottom), (tail_center, BUBBLE_HEIGHT - 3)], fill=(255, 246, 250, 246), outline=(80, 48, 72, 235))
        y = 11
        for line in self.wrapped_lines(text, draw, font):
            bbox = draw.textbbox((0, 0), line, font=font)
            draw.text(((BUBBLE_WIDTH - (bbox[2] - bbox[0])) // 2, y), line, font=font, fill=(70, 44, 64, 255))
            y += 19

        self.image = image
        self.visible = True
        self.update_position(force_render=True)
        win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNOACTIVATE)
        user32.SetTimer(self.owner.hwnd, BUBBLE_TIMER_ID, BUBBLE_MS, 0)

    def hide(self) -> None:
        self.visible = False
        if self.hwnd:
            win32gui.ShowWindow(self.hwnd, win32con.SW_HIDE)

    def compute_position(self) -> tuple[int, int]:
        bbox = self.owner.pet_bbox
        pet_center_x = self.owner.display_x + self.owner.pet_left + (bbox[0] + bbox[2]) // 2
        pet_top_y = self.owner.display_y + self.owner.pet_top + bbox[1]
        x = pet_center_x - BUBBLE_WIDTH // 2
        y = pet_top_y - BUBBLE_HEIGHT + 10
        work = get_work_area_near(self.owner.display_x, self.owner.display_y)
        return (
            int(clamp(x, work[0] + 4, work[2] - BUBBLE_WIDTH - 4)),
            int(clamp(y, work[1] + 4, work[3] - BUBBLE_HEIGHT - 4)),
        )

    def update_position(self, force_render: bool = False) -> None:
        if not self.hwnd or not self.visible or self.image is None:
            return
        x, y = self.compute_position()
        if force_render or x != self.x or y != self.y:
            self.x, self.y = x, y
            self.renderer.render(self.hwnd, self.image, x, y)

    def destroy(self) -> None:
        if self.hwnd:
            win32gui.DestroyWindow(self.hwnd)
            self.hwnd = None

    def wnd_proc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)


class DesktopPet:
    def __init__(self) -> None:
        self.hinst = win32api.GetModuleHandle(None)
        self.hwnd: int | None = None
        self.icon = self.load_icon()
        self.pet_image, self.alpha_mask, self.hit_mask, self.pet_left, self.pet_top = self.load_pet_image()
        self.pet_bbox = self.pet_image.getbbox() or (0, 0, self.pet_image.width, self.pet_image.height)
        self.window_image = self.compose_window_image()
        self.renderer = LayeredWindowRenderer(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.bubble: SpeechBubble | None = None

        self.dragging = False
        self.mouse_down = False
        self.right_down = False
        self.menu_open = False
        self.drag_offset = (0, 0)
        self.down_cursor = (0, 0)
        self.walking_enabled = True
        self.special_enabled = True
        self.follow_mouse = False
        self.topmost = True
        self.visible = True
        self.busy = False
        self.path: list[Step] = []
        self.logical_x = 0.0
        self.logical_y = 0.0
        self.display_x = 0
        self.display_y = 0
        self.direction = 1
        self.next_walk_at = time.monotonic() + 1.4
        self.next_special_at = time.monotonic() + 5.0
        self.idle_phase = random.random() * 10

        self.register_class()
        self.create_window()
        self.bubble = SpeechBubble(self)
        self.create_tray()
        self.say("我是艾玛，左键点我会说话，右键有菜单。")

    def load_icon(self):
        if APP_ICON.exists():
            return win32gui.LoadImage(self.hinst, str(APP_ICON), win32con.IMAGE_ICON, 0, 0, win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE)
        return win32gui.LoadIcon(0, win32con.IDI_APPLICATION)

    def load_pet_image(self) -> tuple[Image.Image, Image.Image, Image.Image, int, int]:
        source = Image.open(PET_IMAGE).convert("RGBA")
        ratio = PET_HEIGHT / source.height
        width = int(source.width * ratio)
        image = source.resize((width, PET_HEIGHT), Image.Resampling.LANCZOS)
        alpha = image.getchannel("A")
        hit_mask = alpha.filter(ImageFilter.MaxFilter(15))
        pet_left = (WINDOW_WIDTH - width) // 2
        pet_top = WINDOW_HEIGHT - PET_HEIGHT
        return image, alpha, hit_mask, pet_left, pet_top

    def compose_window_image(self) -> Image.Image:
        canvas = Image.new("RGBA", (WINDOW_WIDTH, WINDOW_HEIGHT), (0, 0, 0, 0))
        canvas.alpha_composite(self.pet_image, (self.pet_left, self.pet_top))
        return canvas

    def register_class(self) -> None:
        wndclass = win32gui.WNDCLASS()
        wndclass.hInstance = self.hinst
        wndclass.lpszClassName = "NativeAimaDesktopPet"
        wndclass.lpfnWndProc = self.wnd_proc
        wndclass.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
        wndclass.hIcon = self.icon
        try:
            win32gui.RegisterClass(wndclass)
        except win32gui.error:
            pass

    def create_window(self) -> None:
        work = get_work_area_near(0, 0)
        self.logical_x = work[2] - WINDOW_WIDTH - 70
        self.logical_y = work[3] - WINDOW_HEIGHT - 20
        self.display_x = int(self.logical_x)
        self.display_y = int(self.logical_y)
        ex_style = win32con.WS_EX_LAYERED | win32con.WS_EX_TOPMOST | win32con.WS_EX_APPWINDOW
        self.hwnd = win32gui.CreateWindowEx(ex_style, "NativeAimaDesktopPet", APP_TITLE, win32con.WS_POPUP, int(self.logical_x), int(self.logical_y), WINDOW_WIDTH, WINDOW_HEIGHT, 0, 0, self.hinst, None)
        win32gui.SendMessage(self.hwnd, win32con.WM_SETICON, win32con.ICON_SMALL, self.icon)
        win32gui.SendMessage(self.hwnd, win32con.WM_SETICON, win32con.ICON_BIG, self.icon)
        self.render()
        win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNORMAL)
        user32.SetTimer(self.hwnd, TIMER_ID, TIMER_MS, 0)

    def create_tray(self) -> None:
        flags = win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, (self.hwnd, TRAY_UID, flags, WM_TRAYICON, self.icon, APP_TITLE))

    def destroy_tray(self) -> None:
        if self.hwnd:
            try:
                win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.hwnd, TRAY_UID))
            except Exception:
                pass

    def render(self) -> None:
        if self.hwnd:
            self.renderer.render(self.hwnd, self.window_image, self.display_x, self.display_y)
        if self.bubble:
            self.bubble.update_position()

    def hit_test_alpha(self, local_x: int, local_y: int) -> bool:
        img_x = local_x - self.pet_left
        img_y = local_y - self.pet_top
        if img_x < 0 or img_y < 0 or img_x >= self.hit_mask.width or img_y >= self.hit_mask.height:
            return False
        return self.hit_mask.getpixel((img_x, img_y)) > ALPHA_HIT_THRESHOLD

    def cursor_is_over_pet(self, loose: bool = False) -> bool:
        cursor_x, cursor_y = win32gui.GetCursorPos()
        local_x = cursor_x - self.display_x
        local_y = cursor_y - self.display_y
        if self.hit_test_alpha(local_x, local_y):
            return True
        if not loose:
            return False
        bbox = self.pet_bbox
        left = self.pet_left + bbox[0] - 18
        top = self.pet_top + bbox[1] - 18
        right = self.pet_left + bbox[2] + 18
        bottom = self.pet_top + bbox[3] + 18
        return left <= local_x <= right and top <= local_y <= bottom

    def clamp_position(self, x: float, y: float) -> tuple[float, float]:
        work = get_work_area_near(int(x + WINDOW_WIDTH // 2), int(y + WINDOW_HEIGHT // 2))
        return (
            clamp(x, work[0] + 2, work[2] - WINDOW_WIDTH - 2),
            clamp(y, work[1] + 2, work[3] - WINDOW_HEIGHT - 2),
        )

    def move_pet(self, x: float, y: float, *, direct: bool = False) -> None:
        self.logical_x, self.logical_y = self.clamp_position(x, y)
        if direct:
            self.display_x = int(round(self.logical_x))
            self.display_y = int(round(self.logical_y))
            self.render()

    def set_topmost(self, enabled: bool) -> None:
        self.topmost = enabled
        insert_after = win32con.HWND_TOPMOST if enabled else win32con.HWND_NOTOPMOST
        win32gui.SetWindowPos(self.hwnd, insert_after, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)

    def say(self, text: str) -> None:
        if self.bubble:
            self.bubble.show(text)

    def append_checked(self, menu, command_id: int, label: str, checked: bool) -> None:
        win32gui.AppendMenu(menu, win32con.MF_STRING | (win32con.MF_CHECKED if checked else 0), command_id, label)

    def show_menu(self) -> None:
        self.menu_open = True
        menu = None
        try:
            menu = win32gui.CreatePopupMenu()
            self.append_checked(menu, MENU_WALKING, "随机走动", self.walking_enabled)
            self.append_checked(menu, MENU_SPECIAL, "自动特殊事件", self.special_enabled)
            self.append_checked(menu, MENU_FOLLOW_MOUSE, "随鼠标移动模式", self.follow_mouse)
            self.append_checked(menu, MENU_TOPMOST, "窗口置顶", self.topmost)
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            event_menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(event_menu, win32con.MF_STRING, MENU_EVENT_JUMP, "跳上浏览器顶部")
            win32gui.AppendMenu(event_menu, win32con.MF_STRING, MENU_EVENT_PATROL, "在浏览器边框走动")
            win32gui.AppendMenu(event_menu, win32con.MF_STRING, MENU_EVENT_PUSH, "推浏览器走")
            win32gui.AppendMenu(event_menu, win32con.MF_STRING, MENU_EVENT_TUG, "拉着浏览器走")
            win32gui.AppendMenu(event_menu, win32con.MF_STRING, MENU_EVENT_SHAKE, "轻晃浏览器")
            win32gui.AppendMenu(event_menu, win32con.MF_STRING, MENU_EVENT_PEEK, "探头看浏览器")
            win32gui.AppendMenu(menu, win32con.MF_POPUP, event_menu, "主动触发特殊事件")
            win32gui.AppendMenu(menu, win32con.MF_STRING, MENU_SPECIAL_NOW, "随机触发特殊事件")
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            win32gui.AppendMenu(menu, win32con.MF_STRING, MENU_HIDE, "隐藏桌宠")
            win32gui.AppendMenu(menu, win32con.MF_STRING, MENU_EXIT, "退出桌宠")
            win32gui.SetForegroundWindow(self.hwnd)
            x, y = win32gui.GetCursorPos()
            flags = win32con.TPM_LEFTALIGN | win32con.TPM_RIGHTBUTTON | win32con.TPM_RETURNCMD
            command_id = win32gui.TrackPopupMenu(menu, flags, x, y, 0, self.hwnd, None)
            win32gui.PostMessage(self.hwnd, win32con.WM_NULL, 0, 0)
            if command_id:
                self.handle_command(command_id)
        finally:
            if menu:
                win32gui.DestroyMenu(menu)
            self.menu_open = False

    def show_tray_menu(self) -> None:
        menu = None
        try:
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, win32con.MF_STRING, MENU_SHOW, "显示桌宠")
            win32gui.AppendMenu(menu, win32con.MF_STRING, MENU_HIDE, "隐藏桌宠")
            win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            win32gui.AppendMenu(menu, win32con.MF_STRING, MENU_EXIT, "退出桌宠")
            win32gui.SetForegroundWindow(self.hwnd)
            x, y = win32gui.GetCursorPos()
            flags = win32con.TPM_LEFTALIGN | win32con.TPM_RIGHTBUTTON | win32con.TPM_RETURNCMD
            command_id = win32gui.TrackPopupMenu(menu, flags, x, y, 0, self.hwnd, None)
            win32gui.PostMessage(self.hwnd, win32con.WM_NULL, 0, 0)
            if command_id:
                self.handle_command(command_id)
        finally:
            if menu:
                win32gui.DestroyMenu(menu)

    def smooth_path(self, target_x: float, target_y: float, speed: float = 180.0) -> list[Step]:
        start_x = self.logical_x
        start_y = self.logical_y
        distance = max(1.0, math.hypot(target_x - start_x, target_y - start_y))
        steps = max(24, int(distance / speed * 60))
        points: list[Step] = []
        for i in range(1, steps + 1):
            t = i / steps
            eased = t * t * (3 - 2 * t)
            x = start_x + (target_x - start_x) * eased
            y = start_y + (target_y - start_y) * eased
            cx, cy = self.clamp_position(x, y)
            points.append(Step(cx, cy))
        return points

    def line_path(self, start_x: float, start_y: float, end_x: float, end_y: float, steps: int, browser: BrowserWindow | None = None) -> list[Step]:
        points: list[Step] = []
        for i in range(1, steps + 1):
            t = i / steps
            x = start_x + (end_x - start_x) * t
            y = start_y + (end_y - start_y) * t
            cx, cy = self.clamp_position(x, y)
            if browser:
                bx = round(browser.left + (end_x - start_x) * t)
                by = round(browser.top + (end_y - start_y) * t)
                points.append(Step(cx, cy, browser.hwnd, bx, by))
            else:
                points.append(Step(cx, cy))
        return points

    def walk_randomly(self) -> None:
        if self.busy or not self.walking_enabled or self.follow_mouse:
            return
        dx = random.randint(80, 150) * self.direction
        dy = random.randint(-24, 24)
        if random.random() > 0.68:
            self.direction *= -1
        self.path = self.smooth_path(self.logical_x + dx, self.logical_y + dy, 145.0)
        self.busy = True

    def browser_or_none(self) -> BrowserWindow | None:
        windows = get_browser_windows(self.hwnd)
        return windows[0] if windows else None

    def require_browser_event(self, event_fn) -> None:
        browser = self.browser_or_none()
        if not browser:
            self.say("没有找到浏览器窗口，我先散步一下。")
            self.walk_randomly()
            return
        event_fn(browser)

    def run_special_event(self) -> None:
        if self.busy:
            return
        self.require_browser_event(random.choice([
            self.event_jump_border,
            self.event_patrol_border,
            self.event_push_browser,
            self.event_tug_browser,
            self.event_shake_browser,
            self.event_peek_browser,
        ]))

    def event_jump_border(self, browser: BrowserWindow) -> None:
        self.say("我跳到浏览器顶部啦。")
        x = browser.left + browser.width // 2 - WINDOW_WIDTH // 2
        y = browser.top - WINDOW_HEIGHT + 44
        self.path = self.smooth_path(x, y, 230.0)
        self.busy = True

    def event_patrol_border(self, browser: BrowserWindow) -> None:
        self.say("边框巡逻开始。")
        y = browser.top - WINDOW_HEIGHT + 44
        left_x = browser.left + 18
        right_x = browser.right - WINDOW_WIDTH - 18
        self.path = self.smooth_path(left_x, y, 230.0)
        self.path += self.line_path(left_x, y, right_x, y, 96)
        self.path += self.line_path(right_x, y, browser.left + browser.width // 2 - WINDOW_WIDTH // 2, y, 58)
        self.busy = True

    def event_push_browser(self, browser: BrowserWindow) -> None:
        self.say("嘿咻，我推着浏览器走。")
        distance = 170
        start_x = browser.left - WINDOW_WIDTH + 48
        start_y = browser.top + min(230, max(86, browser.height // 2)) - WINDOW_HEIGHT // 2
        self.path = self.smooth_path(start_x, start_y, 230.0)
        # During the push phase the pet and browser share the same progress curve,
        # so the browser looks like it is being pushed rather than nudged once.
        self.path += self.line_path(start_x, start_y, start_x + distance, start_y, 72, browser)
        self.busy = True

    def event_tug_browser(self, browser: BrowserWindow) -> None:
        self.say("我拉着浏览器走一小段。")
        distance = -135
        start_x = browser.left - WINDOW_WIDTH + 58
        start_y = browser.top + min(220, max(86, browser.height // 2)) - WINDOW_HEIGHT // 2
        self.path = self.smooth_path(start_x, start_y, 220.0)
        self.path += self.line_path(start_x, start_y, start_x + distance, start_y, 62, browser)
        self.busy = True

    def event_shake_browser(self, browser: BrowserWindow) -> None:
        self.say("轻轻晃一下浏览器。")
        x = browser.left + browser.width // 2 - WINDOW_WIDTH // 2
        y = browser.top - WINDOW_HEIGHT + 44
        path = self.smooth_path(x, y, 230.0)
        for offset in [12, -12, 10, -10, 6, -6, 0]:
            fake = BrowserWindow(browser.hwnd, browser.left + offset, browser.top, browser.right + offset, browser.bottom, browser.width, browser.height, browser.title, browser.process)
            path.append(Step(*self.clamp_position(x + offset, y), fake.hwnd, fake.left, fake.top))
        self.path = path
        self.busy = True

    def event_peek_browser(self, browser: BrowserWindow) -> None:
        self.say("我从边上探头看看。")
        x = browser.right - 120
        y = browser.top + 72
        self.path = self.smooth_path(x, y, 220.0)
        self.path += self.line_path(x, y, x - 22, y, 18)
        self.path += self.line_path(x - 22, y, x, y, 18)
        self.busy = True

    def follow_cursor(self) -> None:
        if self.dragging or self.busy or not self.follow_mouse:
            return
        cursor_x, cursor_y = win32gui.GetCursorPos()
        target_x = cursor_x + 26
        target_y = cursor_y + 18
        nx = self.logical_x + (target_x - self.logical_x) * 0.08
        ny = self.logical_y + (target_y - self.logical_y) * 0.08
        self.logical_x, self.logical_y = self.clamp_position(nx, ny)

    def tick(self) -> None:
        now = time.monotonic()
        self.poll_mouse_buttons()
        if self.path:
            step = self.path.pop(0)
            self.logical_x, self.logical_y = step.x, step.y
            if step.browser_hwnd and step.browser_x is not None and step.browser_y is not None:
                set_window_position(step.browser_hwnd, step.browser_x, step.browser_y)
            if not self.path:
                self.busy = False
        elif not self.dragging:
            self.follow_cursor()
            self.idle_phase += 0.09
            if self.walking_enabled and now >= self.next_walk_at and not self.follow_mouse:
                self.next_walk_at = now + random.uniform(2.0, 4.0)
                self.walk_randomly()
            if self.special_enabled and now >= self.next_special_at:
                self.next_special_at = now + random.uniform(10.0, 20.0)
                self.run_special_event()

        bob = 0 if self.dragging or self.path else int(round(3 * math.sin(self.idle_phase)))
        self.display_x = int(round(self.logical_x))
        self.display_y = int(round(self.clamp_position(self.logical_x, self.logical_y + bob)[1]))
        self.render()

    def poll_mouse_buttons(self) -> None:
        left_is_down = bool(user32.GetAsyncKeyState(win32con.VK_LBUTTON) & 0x8000)
        right_is_down = bool(user32.GetAsyncKeyState(win32con.VK_RBUTTON) & 0x8000)

        if right_is_down and not self.right_down and not self.menu_open and self.cursor_is_over_pet(loose=True):
            self.right_down = True
            self.mouse_down = False
            self.dragging = False
            try:
                win32gui.ReleaseCapture()
            except Exception:
                pass
            self.show_menu()
        elif not right_is_down:
            self.right_down = False

        if self.mouse_down and not left_is_down:
            was_dragging = self.dragging
            self.dragging = False
            self.mouse_down = False
            try:
                win32gui.ReleaseCapture()
            except Exception:
                pass
            if not was_dragging:
                self.say(random.choice(CLICK_LINES))

    def handle_command(self, command_id: int) -> None:
        if command_id == MENU_WALKING:
            self.walking_enabled = not self.walking_enabled
        elif command_id == MENU_SPECIAL:
            self.special_enabled = not self.special_enabled
            self.next_special_at = time.monotonic() + 5.0
        elif command_id == MENU_FOLLOW_MOUSE:
            self.follow_mouse = not self.follow_mouse
            self.path.clear()
            self.busy = False
            self.say("随鼠标移动模式已" + ("开启。" if self.follow_mouse else "关闭。"))
        elif command_id == MENU_SPECIAL_NOW:
            self.run_special_event()
        elif command_id == MENU_EVENT_JUMP:
            self.require_browser_event(self.event_jump_border)
        elif command_id == MENU_EVENT_PATROL:
            self.require_browser_event(self.event_patrol_border)
        elif command_id == MENU_EVENT_PUSH:
            self.require_browser_event(self.event_push_browser)
        elif command_id == MENU_EVENT_TUG:
            self.require_browser_event(self.event_tug_browser)
        elif command_id == MENU_EVENT_SHAKE:
            self.require_browser_event(self.event_shake_browser)
        elif command_id == MENU_EVENT_PEEK:
            self.require_browser_event(self.event_peek_browser)
        elif command_id == MENU_TOPMOST:
            self.set_topmost(not self.topmost)
        elif command_id == MENU_HIDE:
            self.visible = False
            win32gui.ShowWindow(self.hwnd, win32con.SW_HIDE)
        elif command_id == MENU_SHOW:
            self.visible = True
            win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNORMAL)
        elif command_id == MENU_EXIT:
            win32gui.DestroyWindow(self.hwnd)

    def maybe_start_drag(self) -> None:
        if self.dragging or not self.mouse_down:
            return
        cursor_x, cursor_y = win32gui.GetCursorPos()
        if abs(cursor_x - self.down_cursor[0]) + abs(cursor_y - self.down_cursor[1]) >= CLICK_DRAG_THRESHOLD:
            self.dragging = True
            self.busy = False
            self.follow_mouse = False
            self.path.clear()
            self.drag_offset = (cursor_x - self.logical_x, cursor_y - self.logical_y)

    def wnd_proc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == win32con.WM_NCHITTEST:
            x = signed_word(lparam)
            y = signed_word(lparam >> 16)
            local_x = x - self.display_x
            local_y = y - self.display_y
            if self.dragging or self.hit_test_alpha(local_x, local_y):
                return win32con.HTCLIENT
            return win32con.HTTRANSPARENT
        if msg == win32con.WM_LBUTTONDOWN:
            self.mouse_down = True
            self.down_cursor = win32gui.GetCursorPos()
            self.path.clear()
            win32gui.SetCapture(hwnd)
            return 0
        if msg == win32con.WM_MOUSEMOVE:
            if self.mouse_down:
                self.maybe_start_drag()
            if self.dragging:
                cursor_x, cursor_y = win32gui.GetCursorPos()
                self.move_pet(cursor_x - self.drag_offset[0], cursor_y - self.drag_offset[1], direct=True)
            return 0
        if msg == win32con.WM_LBUTTONUP:
            was_dragging = self.dragging
            self.dragging = False
            self.mouse_down = False
            try:
                win32gui.ReleaseCapture()
            except Exception:
                pass
            if not was_dragging:
                self.say(random.choice(CLICK_LINES))
            return 0
        if msg == win32con.WM_RBUTTONDOWN:
            self.show_menu()
            return 0
        if msg == win32con.WM_RBUTTONUP:
            return 0
        if msg == win32con.WM_CONTEXTMENU:
            self.show_menu()
            return 0
        if msg == win32con.WM_COMMAND:
            self.handle_command(wparam & 0xFFFF)
            return 0
        if msg == win32con.WM_TIMER and wparam == TIMER_ID:
            self.tick()
            return 0
        if msg == win32con.WM_TIMER and wparam == BUBBLE_TIMER_ID:
            user32.KillTimer(hwnd, BUBBLE_TIMER_ID)
            if self.bubble:
                self.bubble.hide()
            return 0
        if msg == WM_TRAYICON:
            if lparam == win32con.WM_RBUTTONUP:
                self.show_tray_menu()
            elif lparam == win32con.WM_LBUTTONUP:
                self.handle_command(MENU_HIDE if self.visible else MENU_SHOW)
            return 0
        if msg == win32con.WM_DESTROY:
            self.destroy_tray()
            if self.bubble:
                self.bubble.destroy()
            user32.KillTimer(hwnd, TIMER_ID)
            user32.KillTimer(hwnd, BUBBLE_TIMER_ID)
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)


def main() -> None:
    if not PET_IMAGE.exists():
        raise FileNotFoundError(f"Missing pet image: {PET_IMAGE}")
    pet = DesktopPet()
    win32gui.PumpMessages()
    _ = pet


if __name__ == "__main__":
    main()
