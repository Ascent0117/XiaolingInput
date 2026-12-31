"""Short, anti-aliased waveform capsule rendered as a native layered window."""
from __future__ import annotations

import ctypes as C
from ctypes import wintypes as W
import math
import time
import winreg
from PIL import Image, ImageDraw, ImageFilter, ImageChops
from native import user32, kernel32, gdi32, bind, WNDCLASS, WNDPROC


SIZE_FACTORS = {'compact': 1.0, 'standard': 1.5, 'large': 1.75}


def render_frame(progress=1.0, level=.5, phase='recording', clock=0.0, heights=None, theme='dark', palette='mint', size='standard'):
    """Three-times supersampling, round waveform ends and a soft ambient shadow."""
    scale = 3
    image = Image.new('RGBA', (240 * scale, 112 * scale))
    shadow = Image.new('RGBA', image.size)
    p = max(0.0, progress)
    width = (50 + 22 * p) * scale
    height = (12 + 4 * p) * scale
    cx, cy = 120 * scale, (56 + 2 * (1 - min(p, 1))) * scale
    box = (cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2)
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((box[0], box[1] + 1 * scale, box[2], box[3] + 1 * scale),
                         radius=height / 2, fill=(0, 0, 0, 52))
    image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(2 * scale)))
    draw = ImageDraw.Draw(image)
    background = (244, 244, 242, 255) if theme == 'light' else (45, 46, 49, 255)
    draw.rounded_rectangle(box, radius=height / 2, fill=background)
    accents = {'mint': ((83, 97, 92), (211, 218, 214)), 'blue': ((77, 89, 105), (203, 212, 226)),
               'dusk': ((103, 86, 97), (224, 209, 218)), 'graphite': ((83, 84, 89), (218, 218, 223))}
    ink = accents.get(palette, accents['graphite'])[theme != 'light'] + (255,)
    if phase == 'done':
        draw.line([(cx - 4 * scale, cy), (cx - scale, cy + 3 * scale),
                   (cx + 5 * scale, cy - 3 * scale)], fill=ink,
                  width=3 * scale, joint='curve')
        for x, y in ((cx - 4 * scale, cy), (cx + 5 * scale, cy - 3 * scale)):
            draw.ellipse((x - 1.5 * scale, y - 1.5 * scale, x + 1.5 * scale, y + 1.5 * scale), fill=ink)
    elif phase == 'error':
        draw.rounded_rectangle((cx - 1.5 * scale, cy - 6 * scale, cx + 1.5 * scale, cy + 3 * scale), radius=1.5 * scale, fill=(255, 186, 121, 255))
        draw.ellipse((cx - 1.5 * scale, cy + 4 * scale, cx + 1.5 * scale, cy + 6 * scale), fill=(255, 186, 121, 255))
    else:
        for index in range(7):
            if heights is not None:
                bar_height = heights[index]
            elif phase == 'processing':
                bar_height = 5 + 10 * (.5 + .5 * math.sin(clock * 6 - index * .65))
            else:
                shape = (.45, .68, .9, 1, .86, .65, .43)[index]
                modulation = .63 + .37 * math.sin(clock * (7 + index * .3) + index * 1.25) ** 2
                bar_height = 4 + 24 * level * shape * modulation
            x = cx + (index - 3) * 5 * scale
            h = max(2, bar_height * .37) * scale * (.75 + .25 * min(p, 1))
            draw.rounded_rectangle((x - scale, cy - h / 2, x + scale, cy + h / 2),
                                   radius=scale, fill=ink)
    factor = SIZE_FACTORS[size]
    w, h = round(240 * factor), round(112 * factor)
    scaled = image.resize((w, h), Image.Resampling.LANCZOS)
    left, top = (w - 240) // 2, (h - 112) // 2
    image = scaled.crop((left, top, left + 240, top + 112))
    if p < 1:
        image.putalpha(image.getchannel('A').point(lambda value: int(value * min(1, p * 1.4))))
    return image


class BITMAPINFOHEADER(C.Structure):
    _fields_ = [('biSize', W.DWORD), ('biWidth', W.LONG), ('biHeight', W.LONG),
                ('biPlanes', W.WORD), ('biBitCount', W.WORD), ('biCompression', W.DWORD),
                ('biSizeImage', W.DWORD), ('biXPelsPerMeter', W.LONG), ('biYPelsPerMeter', W.LONG),
                ('biClrUsed', W.DWORD), ('biClrImportant', W.DWORD)]


class BITMAPINFO(C.Structure):
    _fields_ = [('bmiHeader', BITMAPINFOHEADER), ('colors', W.DWORD * 3)]


class BLENDFUNCTION(C.Structure):
    _fields_ = [('BlendOp', C.c_ubyte), ('BlendFlags', C.c_ubyte),
                ('SourceConstantAlpha', C.c_ubyte), ('AlphaFormat', C.c_ubyte)]


class MONITORINFO(C.Structure):
    _fields_ = [('cbSize', W.DWORD), ('rcMonitor', W.RECT), ('rcWork', W.RECT), ('dwFlags', W.DWORD)]


def bottom_taskbar_edge(monitor, bar):
    """Return the visible top of a bottom-docked taskbar on this monitor."""
    center_x = (monitor.left + monitor.right) // 2
    if not bar.left <= center_x < bar.right or bar.right - bar.left <= bar.bottom - bar.top:
        return None
    if bar.bottom < monitor.bottom or bar.top < (monitor.top + monitor.bottom) // 2:
        return None
    # Other screens below this one can share the same horizontal coordinates.
    if bar.top > monitor.bottom:
        return None
    return min(bar.top, monitor.bottom)


bind(user32, 'FindWindowExW', W.HWND, W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR)
bind(user32, 'GetWindowRect', W.BOOL, W.HWND, C.POINTER(W.RECT))
bind(user32, 'IsWindowVisible', W.BOOL, W.HWND)
bind(user32, 'MonitorFromWindow', W.HANDLE, W.HWND, W.DWORD)
bind(user32, 'GetMonitorInfoW', W.BOOL, W.HANDLE, C.POINTER(MONITORINFO))
bind(gdi32, 'CreateCompatibleDC', W.HDC, W.HDC)
bind(gdi32, 'CreateDIBSection', W.HBITMAP, W.HDC, C.POINTER(BITMAPINFO), W.UINT, C.POINTER(C.c_void_p), W.HANDLE, W.DWORD)
bind(gdi32, 'SelectObject', W.HANDLE, W.HDC, W.HANDLE)
bind(gdi32, 'DeleteObject', W.BOOL, W.HANDLE)
bind(gdi32, 'DeleteDC', W.BOOL, W.HDC)
bind(user32, 'UpdateLayeredWindow', W.BOOL, W.HWND, W.HDC, C.POINTER(W.POINT), C.POINTER(W.SIZE),
     W.HDC, C.POINTER(W.POINT), W.DWORD, C.POINTER(BLENDFUNCTION), W.DWORD)


class Capsule:
    def __init__(self, root, level_provider):
        self.root, self.level_provider = root, level_provider
        self.visible = False
        self.phase = 'recording'
        self.direction = 1
        self.progress = 0
        self.transition = time.perf_counter()
        self.envelope = 0
        self.heights = [4.0] * 7
        self.theme_mode, self.palette, self.size = 'system', 'mint', 'standard'
        self._proc = WNDPROC(user32.DefWindowProcW)
        instance = kernel32.GetModuleHandleW(None)
        name = f'VoiceBridgeCapsule_{id(self)}'
        wc = WNDCLASS(lpfnWndProc=self._proc, hInstance=instance, lpszClassName=name)
        user32.RegisterClassW(C.byref(wc))
        # Layered + tool window + no activate + click-through, with no taskbar entry.
        self.hwnd = user32.CreateWindowExW(0x80000 | 0x80 | 0x08000000 | 0x20,
            name, '', 0x80000000, 0, 0, 240, 112, None, None, instance, None)
        if not self.hwnd:
            raise OSError('无法创建胶囊动画窗口。')
        self.dc = gdi32.CreateCompatibleDC(None)
        self.scale = 1.0
        self.bitmap = None
        self.bits = C.c_void_p()
        self.original_bitmap = None
        self.resize_buffer(240, 112)
        self.root.after(16, self.tick)

    def resize_buffer(self, width, height):
        if self.bitmap:
            gdi32.SelectObject(self.dc, self.original_bitmap)
            gdi32.DeleteObject(self.bitmap)
        self.width, self.height = width, height
        info = BITMAPINFO(bmiHeader=BITMAPINFOHEADER(C.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0, width * height * 4, 0, 0, 0, 0))
        self.bitmap = gdi32.CreateDIBSection(self.dc, C.byref(info), 0, C.byref(self.bits), None, 0)
        if not self.bitmap:
            raise OSError('无法创建胶囊图像缓冲区。')
        self.original_bitmap = gdi32.SelectObject(self.dc, self.bitmap)

    def show(self, phase='recording'):
        self.phase = phase
        if not self.visible or self.direction < 0:
            self.transition = time.perf_counter()
            self.direction = 1
            self.visible = True
            target = user32.GetForegroundWindow()
            dpi_fn = getattr(user32, 'GetDpiForWindow', None)
            if dpi_fn:
                dpi_fn.argtypes, dpi_fn.restype = [W.HWND], W.UINT
                self.scale = max(1, dpi_fn(target) / 96)
            width, height = round(240 * self.scale), round(112 * self.scale)
            if (width, height) != (self.width, self.height):
                self.resize_buffer(width, height)
            self.monitor = user32.MonitorFromWindow(target, 2)
            self.last_position_update = 0
            self.update_position()
            user32.SetWindowPos(self.hwnd, W.HWND(-1), self.position.x, self.position.y, width, height, 0x10)
            self.draw(0.01, time.perf_counter())
            user32.ShowWindow(self.hwnd, 4)

    def update_position(self):
        info = MONITORINFO(cbSize=C.sizeof(MONITORINFO))
        if not user32.GetMonitorInfoW(self.monitor, C.byref(info)):
            self.monitor = user32.MonitorFromWindow(user32.GetForegroundWindow(), 2)
            user32.GetMonitorInfoW(self.monitor, C.byref(info))
        monitor = info.rcMonitor
        boundary = info.rcWork.bottom
        for class_name in ('Shell_TrayWnd', 'Shell_SecondaryTrayWnd'):
            hwnd = None
            while True:
                hwnd = user32.FindWindowExW(None, hwnd, class_name, None)
                if not hwnd:
                    break
                rect = W.RECT()
                if user32.IsWindowVisible(hwnd) and user32.GetWindowRect(hwnd, C.byref(rect)):
                    edge = bottom_taskbar_edge(monitor, rect)
                    if edge is not None:
                        boundary = edge
                        break
            if hwnd:
                break
        self.position = W.POINT((info.rcWork.left + info.rcWork.right - self.width) // 2,
                                boundary - round((58 + 8 * SIZE_FACTORS[self.size]) * self.scale))

    def set_style(self, mode, palette, size='standard'):
        self.theme_mode, self.palette, self.size = mode, palette, size

    def resolved_theme(self):
        if self.theme_mode != 'system':
            return self.theme_mode
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
                return 'light' if winreg.QueryValueEx(key, 'AppsUseLightTheme')[0] else 'dark'
        except OSError:
            return 'light'

    def hide(self):
        if self.visible and self.direction > 0:
            self.transition = time.perf_counter()
            self.direction = -1
            self.hide_from = min(1, self.progress)

    def draw(self, progress, now):
        target = self.level_provider() if self.phase == 'recording' else 0
        if self.phase == 'preview':
            target = .62 + .28 * math.sin(now * 3)
        # Fast attack, slower release; every bar is driven by the actual audio envelope.
        self.envelope += (target - self.envelope) * (.36 if target > self.envelope else .12)
        for index in range(7):
            if self.phase == 'processing':
                desired = 5 + 10 * (.5 + .5 * math.sin(now * 6 - index * .65))
            else:
                shape = (.45, .68, .9, 1, .86, .65, .43)[index]
                desired = 4 + 24 * self.envelope * shape * (.63 + .37 * math.sin(now * (7 + index * .3) + index * 1.25) ** 2)
            self.heights[index] += (desired - self.heights[index]) * .25
        image = render_frame(progress, self.envelope, self.phase, now, self.heights, self.resolved_theme(), self.palette, self.size)
        if self.scale != 1:
            image = image.resize((self.width, self.height), Image.Resampling.LANCZOS)
        r, g, b, alpha = image.split()
        premultiplied = Image.merge('RGBA', (ImageChops.multiply(r, alpha), ImageChops.multiply(g, alpha), ImageChops.multiply(b, alpha), alpha))
        raw = premultiplied.tobytes('raw', 'BGRA')
        C.memmove(self.bits, raw, len(raw))
        size, origin, blend = W.SIZE(self.width, self.height), W.POINT(0, 0), BLENDFUNCTION(0, 0, 255, 1)
        user32.UpdateLayeredWindow(self.hwnd, None, C.byref(self.position), C.byref(size), self.dc,
            C.byref(origin), 0, C.byref(blend), 2)

    def tick(self):
        if self.visible:
            now = time.perf_counter()
            if now - self.last_position_update >= .032:
                self.update_position()
                self.last_position_update = now
            elapsed = now - self.transition
            if self.direction > 0:
                t = min(1, elapsed / .34)
                # A small, restrained spring overshoot (less than four percent).
                self.progress = 1 + 2 * (t - 1) ** 3 + (t - 1) ** 2
            else:
                t = min(1, elapsed / .24)
                self.progress = self.hide_from * (1 - t * t * (3 - 2 * t))
                if t == 1:
                    self.visible = False
                    user32.ShowWindow(self.hwnd, 0)
            if self.visible:
                self.draw(self.progress, now)
        self.root.after(16, self.tick)

    def close(self):
        user32.DestroyWindow(self.hwnd)
        gdi32.SelectObject(self.dc, self.original_bitmap)
        gdi32.DeleteObject(self.bitmap)
        gdi32.DeleteDC(self.dc)
