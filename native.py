"""Windows integration. No IME registration, DLL injection or keyboard logging."""
from __future__ import annotations

import ctypes as C
from ctypes import wintypes as W
from dataclasses import dataclass
import io
import math
import queue
import struct
import threading
import time
import wave
from collections import deque
from pathlib import Path

user32 = C.WinDLL('user32', use_last_error=True)
kernel32 = C.WinDLL('kernel32', use_last_error=True)
shell32 = C.WinDLL('shell32', use_last_error=True)
winmm = C.WinDLL('winmm', use_last_error=True)
gdi32 = C.WinDLL('gdi32', use_last_error=True)
LRESULT = C.c_ssize_t
WPARAM = C.c_size_t
LPARAM = C.c_ssize_t
WNDPROC = C.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, WPARAM, LPARAM)
HOOKPROC = C.WINFUNCTYPE(LRESULT, C.c_int, WPARAM, LPARAM)


def bind(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = result, args
    return fn


bind(user32, 'GetForegroundWindow', W.HWND)
bind(user32, 'GetWindowThreadProcessId', W.DWORD, W.HWND, C.POINTER(W.DWORD))
bind(user32, 'GetAsyncKeyState', C.c_short, C.c_int)
bind(user32, 'CallNextHookEx', LRESULT, W.HANDLE, C.c_int, WPARAM, LPARAM)
bind(user32, 'SetWindowsHookExW', W.HANDLE, C.c_int, HOOKPROC, W.HINSTANCE, W.DWORD)
bind(user32, 'UnhookWindowsHookEx', W.BOOL, W.HANDLE)
bind(user32, 'DefWindowProcW', LRESULT, W.HWND, W.UINT, WPARAM, LPARAM)
bind(user32, 'PostThreadMessageW', W.BOOL, W.DWORD, W.UINT, WPARAM, LPARAM)
bind(user32, 'PostMessageW', W.BOOL, W.HWND, W.UINT, WPARAM, LPARAM)
bind(user32, 'GetMessageW', C.c_int, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
bind(user32, 'PeekMessageW', W.BOOL, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT)
bind(user32, 'TranslateMessage', W.BOOL, C.POINTER(W.MSG))
bind(user32, 'DispatchMessageW', LRESULT, C.POINTER(W.MSG))
bind(kernel32, 'GetModuleHandleW', W.HMODULE, W.LPCWSTR)
bind(kernel32, 'GetCurrentThreadId', W.DWORD)
bind(user32, 'LoadIconW', W.HICON, W.HINSTANCE, C.c_void_p)
bind(user32, 'DestroyWindow', W.BOOL, W.HWND)
bind(user32, 'ShowWindow', W.BOOL, W.HWND, C.c_int)
bind(user32, 'SetForegroundWindow', W.BOOL, W.HWND)
bind(user32, 'SetWindowPos', W.BOOL, W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT)
bind(user32, 'GetSystemMetrics', C.c_int, C.c_int)


class WNDCLASS(C.Structure):
    _fields_ = [('style', W.UINT), ('lpfnWndProc', WNDPROC), ('cbClsExtra', C.c_int),
                ('cbWndExtra', C.c_int), ('hInstance', W.HINSTANCE), ('hIcon', W.HICON),
                ('hCursor', W.HANDLE), ('hbrBackground', W.HBRUSH),
                ('lpszMenuName', W.LPCWSTR), ('lpszClassName', W.LPCWSTR)]


bind(user32, 'RegisterClassW', W.ATOM, C.POINTER(WNDCLASS))
bind(user32, 'CreateWindowExW', W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD,
     C.c_int, C.c_int, C.c_int, C.c_int, W.HWND, W.HMENU, W.HINSTANCE, C.c_void_p)


class GUITHREADINFO(C.Structure):
    _fields_ = [('cbSize', W.DWORD), ('flags', W.DWORD), ('hwndActive', W.HWND),
                ('hwndFocus', W.HWND), ('hwndCapture', W.HWND), ('hwndMenuOwner', W.HWND),
                ('hwndMoveSize', W.HWND), ('hwndCaret', W.HWND), ('rcCaret', W.RECT)]


bind(user32, 'GetGUIThreadInfo', W.BOOL, W.DWORD, C.POINTER(GUITHREADINFO))


@dataclass(frozen=True)
class Target:
    window: int
    focus: int
    process: int


def current_target():
    hwnd = user32.GetForegroundWindow()
    pid = W.DWORD()
    tid = user32.GetWindowThreadProcessId(hwnd, C.byref(pid))
    info = GUITHREADINFO(cbSize=C.sizeof(GUITHREADINFO))
    focus = 0
    if tid and user32.GetGUIThreadInfo(tid, C.byref(info)):
        focus = info.hwndFocus or 0
    return Target(hwnd or 0, focus, pid.value)


class KEYBDINPUT(C.Structure):
    _fields_ = [('wVk', W.WORD), ('wScan', W.WORD), ('dwFlags', W.DWORD),
                ('time', W.DWORD), ('dwExtraInfo', C.c_size_t)]


class MOUSEINPUT(C.Structure):
    _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('mouseData', W.DWORD),
                ('dwFlags', W.DWORD), ('time', W.DWORD), ('dwExtraInfo', C.c_size_t)]


class INPUTUNION(C.Union):
    _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT)]


class INPUT(C.Structure):
    _anonymous_ = ('u',)
    _fields_ = [('type', W.DWORD), ('u', INPUTUNION)]


bind(user32, 'SendInput', W.UINT, W.UINT, C.POINTER(INPUT), C.c_int)


def text_inputs(text):
    """Windows expects UTF-16 code units, including surrogate pairs for emoji."""
    units = struct.unpack('<' + 'H' * (len(text.encode('utf-16-le')) // 2), text.encode('utf-16-le'))
    events = []
    for unit in units:
        if unit == 13:
            continue
        # Newline is deliberately not mapped to Enter: chat apps could send the message.
        for flags in (4, 6):
            events.append(INPUT(type=1, u=INPUTUNION(ki=KEYBDINPUT(0, unit, flags, 0, 0))))
    return events


def send_text(text, target, held_alt=False):
    deadline = time.monotonic() + 2
    # The keyboard hook consumes Right Alt throughout hold-to-talk.
    modifiers = (0x10, 0x11, 0xA4 if held_alt else 0x12, 0x5B, 0x5C)
    while any(user32.GetAsyncKeyState(key) & 0x8000 for key in modifiers):
        if time.monotonic() > deadline:
            raise RuntimeError('请先松开 Ctrl、Alt、Shift 或 Win 键，再重试输入。')
        time.sleep(.015)
    events = text_inputs(text.replace('\r\n', '\n'))
    if len(events) > 32000:
        raise RuntimeError('文本过长，请从结果框复制。')
    if current_target() != target or not target.window:
        raise RuntimeError('光标或窗口已经变化，结果已保留。请把光标放好，按 右 Alt + 回车 重试。')
    if not events:
        return
    batch = (INPUT * len(events))(*events)
    sent = user32.SendInput(len(batch), batch, C.sizeof(INPUT))
    if sent != len(batch):
        raise RuntimeError(f'系统只接受了 {sent}/{len(batch)} 个输入事件。请检查结果后手动复制，避免重复。')


class KBDLLHOOKSTRUCT(C.Structure):
    _fields_ = [('vkCode', W.DWORD), ('scanCode', W.DWORD), ('flags', W.DWORD),
                ('time', W.DWORD), ('dwExtraInfo', C.c_size_t)]


class RightAltState:
    """Reserve physical Right Alt; ignore autorepeat and software-injected keys."""
    def __init__(self):
        self.down = False
        self.enter_down = self.chord = False
        self.m_down = self.translating = False

    def feed(self, vk, flags, message):
        if flags & 0x10:
            return False, None
        if vk == ord('M'):
            if message in (0x100, 0x104) and (self.m_down or (self.down and not self.chord)):
                if self.m_down:
                    return True, None
                self.m_down = self.chord = self.translating = True
                return True, 'translate'
            if message in (0x101, 0x105) and self.m_down:
                self.m_down = False
                return self.end_translation()
        if vk == 0x0D:
            if message in (0x100, 0x104) and (self.down or self.enter_down):
                first = not self.enter_down and not self.chord
                self.enter_down = self.chord = True
                return True, 'retry' if first else None
            if message in (0x101, 0x105) and self.enter_down:
                self.enter_down = False
                return True, None
        if vk != 0xA5 and not (vk == 0x12 and flags & 1):
            return False, None
        if message in (0x100, 0x104):
            if not self.down:
                self.chord = False
                self.down = True
                return True, 'alt_down'
            return True, None
        if message in (0x101, 0x105):
            was_down, self.down = self.down, False
            if self.translating:
                return self.end_translation()
            return True, 'alt_up' if was_down and not self.chord else None
        return False, None


    def end_translation(self):
        active, self.translating = self.translating, False
        return True, 'translate_end' if active else None


class NOTIFYICONDATA(C.Structure):
    _fields_ = [('cbSize', W.DWORD), ('hWnd', W.HWND), ('uID', W.UINT), ('uFlags', W.UINT),
                ('uCallbackMessage', W.UINT), ('hIcon', W.HICON), ('szTip', W.WCHAR * 128),
                ('dwState', W.DWORD), ('dwStateMask', W.DWORD), ('szInfo', W.WCHAR * 256),
                ('uTimeoutOrVersion', W.UINT), ('szInfoTitle', W.WCHAR * 64), ('dwInfoFlags', W.DWORD),
                ('guidItem', C.c_byte * 16), ('hBalloonIcon', W.HICON)]


bind(shell32, 'Shell_NotifyIconW', W.BOOL, W.DWORD, C.POINTER(NOTIFYICONDATA))
bind(user32, 'CreatePopupMenu', W.HMENU)
bind(user32, 'AppendMenuW', W.BOOL, W.HMENU, W.UINT, C.c_size_t, W.LPCWSTR)
bind(user32, 'DestroyMenu', W.BOOL, W.HMENU)
bind(user32, 'GetCursorPos', W.BOOL, C.POINTER(W.POINT))
bind(user32, 'TrackPopupMenu', W.BOOL, W.HMENU, W.UINT, C.c_int, C.c_int, C.c_int, W.HWND, C.c_void_p)
class DesktopEvents(threading.Thread):
    def __init__(self, events):
        super().__init__(daemon=True, name='RightAltHook')
        self.events, self.ready = events, threading.Event()
        self.error, self.tid = None, 0
        self.enabled = True
        self.key = RightAltState()

    def run(self):
        self.tid = kernel32.GetCurrentThreadId()
        self._hook_proc = HOOKPROC(self.hook_proc)
        self._window_proc = WNDPROC(self.window_proc)
        name = f'VoiceBridgeEvents_{self.tid}'
        instance = kernel32.GetModuleHandleW(None)
        wc = WNDCLASS(lpfnWndProc=self._window_proc, hInstance=instance, lpszClassName=name)
        user32.RegisterClassW(C.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, name, '', 0, 0, 0, 0, 0, None, None, instance, None)
        self.taskbar_created = user32.RegisterWindowMessageW('TaskbarCreated')
        load_icon = bind(user32, 'LoadImageW', W.HANDLE, W.HINSTANCE, W.LPCWSTR, W.UINT, C.c_int, C.c_int, W.UINT)
        tray_icon = load_icon(None, str(Path(__file__).with_name('host')/'xiaoling.ico'), 1, 16, 16, 0x10)
        self.icon = NOTIFYICONDATA(cbSize=C.sizeof(NOTIFYICONDATA), hWnd=self.hwnd, uID=1,
            uFlags=7, uCallbackMessage=0x8001, hIcon=tray_icon or user32.LoadIconW(None, C.c_void_p(32516)),
            szTip='小聆输入法 · 右 Alt 语音输入')
        if not self.hwnd:
            self.error = '无法创建后台窗口。'
            self.ready.set()
            return
        shell32.Shell_NotifyIconW(0, C.byref(self.icon))
        self.hook = user32.SetWindowsHookExW(13, self._hook_proc, instance, 0)
        if not self.hook:
            self.error = '无法启用右 Alt 快捷键：' + str(C.get_last_error())
        self.ready.set()
        msg = W.MSG()
        try:
            while user32.GetMessageW(C.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(C.byref(msg))
                user32.DispatchMessageW(C.byref(msg))
        finally:
            if self.hook:
                user32.UnhookWindowsHookEx(self.hook)
            shell32.Shell_NotifyIconW(2, C.byref(self.icon))
            if tray_icon:
                bind(user32, 'DestroyIcon', W.BOOL, W.HICON)(tray_icon)
            user32.DestroyWindow(self.hwnd)

    def hook_proc(self, code, wp, lp):
        if code >= 0:
            data = C.cast(lp, C.POINTER(KBDLLHOOKSTRUCT)).contents
            if self.enabled or self.key.down or self.key.enter_down or self.key.m_down:
                consumed, event = self.key.feed(data.vkCode, data.flags, wp)
                if consumed:
                    if event and self.enabled:
                        self.events.put((event, current_target() if event in ('alt_down','retry','translate') else None))
                    return 1
        return user32.CallNextHookEx(None, code, wp, lp)

    def window_proc(self, hwnd, message, wp, lp):
        if message == getattr(self, 'taskbar_created', -1) and hasattr(self, 'icon'):
            shell32.Shell_NotifyIconW(0, C.byref(self.icon))
        if message == 0x8001:
            if lp == 0x203:
                self.events.put(('show', None))
            elif lp == 0x205:
                menu = user32.CreatePopupMenu()
                user32.AppendMenuW(menu, 0, 101, '打开小聆')
                user32.AppendMenuW(menu, 0, 102, '暂停 / 恢复右 Alt 快捷键')
                user32.AppendMenuW(menu, 0x800, 0, None)
                user32.AppendMenuW(menu, 0, 103, '退出小聆输入法')
                point = W.POINT()
                user32.GetCursorPos(C.byref(point))
                user32.SetForegroundWindow(hwnd)
                cmd = user32.TrackPopupMenu(menu, 0x100 | 2, point.x, point.y, 0, hwnd, None)
                user32.DestroyMenu(menu)
                user32.PostMessageW(hwnd, 0, 0, 0)
                if cmd:
                    self.events.put(({101: 'show', 102: 'pause', 103: 'quit'}[cmd], None))
        return user32.DefWindowProcW(hwnd, message, wp, lp)

    def close(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, 0x12, 0, 0)


class WAVEFORMATEX(C.Structure):
    _pack_ = 1
    _fields_ = [('wFormatTag', W.WORD), ('nChannels', W.WORD), ('nSamplesPerSec', W.DWORD),
                ('nAvgBytesPerSec', W.DWORD), ('nBlockAlign', W.WORD),
                ('wBitsPerSample', W.WORD), ('cbSize', W.WORD)]


class WAVEHDR(C.Structure):
    pass


WAVEHDR._fields_ = [('lpData', C.c_void_p), ('dwBufferLength', W.DWORD), ('dwBytesRecorded', W.DWORD),
                   ('dwUser', C.c_size_t), ('dwFlags', W.DWORD), ('dwLoops', W.DWORD),
                   ('lpNext', C.POINTER(WAVEHDR)), ('reserved', C.c_size_t)]
bind(winmm, 'waveInOpen', W.UINT, C.POINTER(W.HANDLE), W.UINT, C.POINTER(WAVEFORMATEX), C.c_size_t, C.c_size_t, W.DWORD)
for fn in ('waveInPrepareHeader', 'waveInUnprepareHeader', 'waveInAddBuffer'):
    bind(winmm, fn, W.UINT, W.HANDLE, C.POINTER(WAVEHDR), W.UINT)
for fn in ('waveInStart', 'waveInStop', 'waveInReset', 'waveInClose'):
    bind(winmm, fn, W.UINT, W.HANDLE)
bind(winmm, 'waveInGetErrorTextW', W.UINT, W.UINT, W.LPWSTR, W.UINT)


def mmcheck(code):
    if code:
        msg = C.create_unicode_buffer(256)
        winmm.waveInGetErrorTextW(code, msg, 256)
        raise RuntimeError('麦克风：' + msg.value)


def prepare_pcm(raw):
    """Remove microphone rumble and lift quiet speech with one gain per utterance."""
    import numpy as np

    signal = np.frombuffer(raw, dtype='<i2').astype(np.float32)
    if len(signal) < 320:
        return raw
    offsets = np.arange(-128, 129)
    lowpass = np.sinc(2 * 75 / 16000 * offsets) * np.hamming(len(offsets))
    highpass = -lowpass / lowpass.sum()
    highpass[128] += 1
    padded = np.pad(signal, (128, 128), mode='reflect')
    filtered = np.convolve(padded, highpass.astype(np.float32), mode='valid')
    frames = filtered[:len(filtered) // 320 * 320].reshape(-1, 320)
    loudness = np.sqrt(np.mean(frames * frames, axis=1))
    active = loudness[loudness > max(36, loudness.max() * .075)]
    gain = 1.0
    if active.size:
        gain = min(6.0, max(1.0, 2400 / np.percentile(active, 75)))
    gain = min(gain, 32000 / max(1.0, np.abs(filtered).max()))
    return np.rint(filtered * gain).astype('<i2').tobytes()


class Recorder:
    """Native waveIn, 16 kHz mono PCM. Poll returned buffers off the UI thread."""
    def __init__(self, max_seconds=120):
        self.max_seconds = max_seconds
        self.stop_event = threading.Event()
        self.ready = threading.Event()
        self.error = None
        self.level = 0.0
        self.parts = []
        self.live_queue = None
        self.samples = 0
        self.finished = False

    def start(self):
        self.thread = threading.Thread(target=self.run, daemon=True, name='Microphone')
        self.thread.start()
        if not self.ready.wait(5):
            self.stop_event.set()
            raise RuntimeError('麦克风启动超时。')
        if self.error:
            raise RuntimeError(self.error)

    def run(self):
        handle = W.HANDLE()
        headers = []
        pending = deque()
        try:
            fmt = WAVEFORMATEX(1, 1, 16000, 32000, 2, 16, 0)
            mmcheck(winmm.waveInOpen(C.byref(handle), 0xFFFFFFFF, C.byref(fmt), 0, 0, 0))
            for _ in range(8):
                buf = C.create_string_buffer(1024)
                hdr = WAVEHDR(lpData=C.addressof(buf), dwBufferLength=len(buf))
                mmcheck(winmm.waveInPrepareHeader(handle, C.byref(hdr), C.sizeof(hdr)))
                headers.append((hdr, buf))
                mmcheck(winmm.waveInAddBuffer(handle, C.byref(hdr), C.sizeof(hdr)))
                pending.append(hdr)
            mmcheck(winmm.waveInStart(handle))
            self.ready.set()
            while not self.stop_event.wait(.008):
                # Preserve device queue order when the buffer ring wraps.
                for _ in range(len(pending)):
                    if not pending[0].dwFlags & 1:
                        break
                    hdr = pending.popleft()
                    self.consume(hdr)
                    hdr.dwBytesRecorded = 0
                    mmcheck(winmm.waveInAddBuffer(handle, C.byref(hdr), C.sizeof(hdr)))
                    pending.append(hdr)
                if self.samples >= self.max_seconds * 16000:
                    break
        except Exception as exc:
            self.error = str(exc)
        finally:
            if handle.value:
                winmm.waveInStop(handle)
                winmm.waveInReset(handle)
                for hdr in pending:
                    if hdr.dwBytesRecorded and hdr.dwFlags & 1:
                        self.consume(hdr)
                for hdr, _ in headers:
                    winmm.waveInUnprepareHeader(handle, C.byref(hdr), C.sizeof(hdr))
                winmm.waveInClose(handle)
            self.finished = True
            self.level = 0
            self.ready.set()

    def consume(self, hdr):
        size = min(hdr.dwBytesRecorded, max(0, self.max_seconds * 32000 - self.samples * 2))
        size -= size % 2
        if not size:
            return
        chunk = C.string_at(hdr.lpData, size)
        self.parts.append(chunk)
        values = struct.unpack('<' + 'h' * (size // 2), chunk)
        rms = math.sqrt(sum(v * v for v in values) / len(values)) / 32768
        live = self.live_queue
        if live is not None:
            live.put((chunk, rms))
        self.level = min(1.0, math.sqrt(rms) * 2.7)
        self.samples += size // 2

    def stop(self):
        self.stop_event.set()
        self.thread.join(5)
        if self.thread.is_alive():
            raise RuntimeError('麦克风未能停止，请退出后重试。')
        if self.error:
            raise RuntimeError(self.error)
        out = io.BytesIO()
        with wave.open(out, 'wb') as wav:
            wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            wav.writeframes(prepare_pcm(b''.join(self.parts)))
        self.parts.clear()
        return out.getvalue(), self.samples / 16000
