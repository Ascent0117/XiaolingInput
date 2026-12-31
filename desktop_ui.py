"""Private loopback IPC for the native WPF settings process; no web UI."""
from dataclasses import asdict, replace
import ctypes as C
from ctypes import wintypes as W
import hmac
import http.server
import json
import os
from pathlib import Path
import queue
import secrets
import subprocess
import sys
import threading
import winreg
from native import user32, bind
from updates import Updates


class ResultBuffer:
    def __init__(self): self.text = ''
    def get(self, *_): return self.text
    def delete(self, *_): self.text = ''
    def insert(self, _, text): self.text = text


RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, 'VoiceBridge')[0])
    except OSError:
        return False


def set_autostart(enabled):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            if getattr(sys, 'frozen', False):
                command = [sys.executable, '--background']
            else:
                pythonw = Path(sys.executable).with_name('pythonw.exe')
                command = [str(pythonw if pythonw.exists() else Path(sys.executable)), str(Path(__file__).with_name('app.py')), '--background']
            winreg.SetValueEx(key, 'VoiceBridge', 0, winreg.REG_SZ, subprocess.list2cmdline(command))
        else:
            try: winreg.DeleteValue(key, 'VoiceBridge')
            except FileNotFoundError: pass


def installed_models(directory):
    base = Path(sys.executable if getattr(sys, 'frozen', False) else __file__).parent
    def complete(path):
        return all((path / f).is_file() for f in ('model.bin','tokenizer.json','config.json')) and any(path.glob('vocabulary.*'))
    from engines import qwen_ready
    ready = ['qwen3-asr'] if qwen_ready() else []
    for name in ('tiny','base','small','medium','large-v3-turbo'):
        owner = 'mobiuslabsgmbh' if name == 'large-v3-turbo' else 'Systran'
        repo = directory / 'models' / f'models--{owner}--faster-whisper-{name}'
        try:
            revision = (repo/'refs'/'main').read_text().strip()
            cached = complete(repo/'snapshots'/revision)
        except OSError:
            cached = False
        if cached or (name == 'small' and complete(base/'models'/name)):
            ready.append(name)
    return ready


class DesktopUI:
    def __init__(self, app, smoke=False):
        self.app, self.smoke = app, smoke
        self.updates = Updates(app.store.directory)
        self.token = secrets.token_urlsafe(32)
        self.process = None
        owner = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self): self.handle_api('state')
            def do_POST(self): self.handle_api(self.path.removeprefix('/api/'))
            def handle_api(self, action):
                if self.headers.get('Host') != f'127.0.0.1:{owner.server.server_port}' or not hmac.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + owner.token):
                    self.send_error(401)
                    return
                if self.command == 'GET' and self.path != '/api/state':
                    self.send_error(404)
                    return
                try:
                    length = int(self.headers.get('Content-Length', 0))
                    if not 0 <= length <= 32768: raise ValueError('Request too large')
                    payload = json.loads(self.rfile.read(length)) if length else {}
                    if not isinstance(payload, dict): raise ValueError('Invalid request')
                    reply = queue.Queue(maxsize=1)
                    owner.app.events.put(('ui_request', (action, payload, reply)))
                    result = reply.get(timeout=12)
                    status = 200 if result.get('ok') else 400
                except (ValueError, json.JSONDecodeError, queue.Empty):
                    result, status = {'ok': False, 'error': 'Request failed'}, 400
                raw = json.dumps(result, ensure_ascii=False).encode('utf-8')
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(raw)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                try: self.wfile.write(raw)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError): pass
            def log_message(self, *_): pass
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True, name='NativeUI-IPC')
        self.thread.start()
        self.base_url = f'http://127.0.0.1:{self.server.server_port}'

    def snapshot(self):
        from engines import editor_ready
        settings = asdict(self.app.settings)
        key = settings.pop('api_key')
        settings['has_api_key'] = bool(key)
        settings['autostart'] = autostart_enabled()
        return {'ok': True, 'settings': settings, 'state': self.app.state, 'editor_ready': editor_ready(),
                'model_task': self.app.model_task,
                'update': self.updates.state if hasattr(self, 'updates') else {},
                'installed': installed_models(self.app.store.directory) if hasattr(self.app.store, 'directory') else [],
                'message': self.app.status.get(), 'result': self.app.result.text,
                'paused': bool(self.app.desktop and not self.app.desktop.enabled)}

    def handle_request(self, action, payload):
        if action == 'state': return self.snapshot()
        if action == 'save':
            patch = payload.get('patch', {})
            allowed = set(self.app.settings.__dataclass_fields__)
            if not isinstance(patch, dict) or not set(patch) <= allowed:
                raise ValueError('Invalid settings')
            speech_keys = {'engine', 'interaction', 'local_model', 'local_device', 'language', 'api_key', 'punctuation', 'live_input', 'ai_clean', 'timeout', 'translation_target'}
            if self.app.state != 'idle' and set(patch) & speech_keys:
                raise RuntimeError('请先结束当前任务。')
            settings = replace(self.app.settings, **patch)
            settings.validate(require_service=False)
            previous = autostart_enabled()
            changed_startup = 'autostart' in patch and patch['autostart'] != previous
            if changed_startup: set_autostart(settings.autostart)
            try:
                self.app.store.save(settings)
            except Exception:
                if changed_startup: set_autostart(previous)
                raise
            previous_settings = self.app.settings
            self.app.settings = settings
            if settings.live_input and any(getattr(previous_settings,k)!=getattr(settings,k)
                                           for k in ('live_input','engine','local_model','local_device')):
                self.app.preload_live()
            for key, value in asdict(settings).items(): self.app.vars[key].set(value)
            self.app.capsule.set_style(settings.theme_mode, settings.palette, settings.capsule_size)
            return self.snapshot()
        if action == 'check_update':
            self.updates.start()
        elif action == 'install_update':
            if self.app.state != 'idle':
                raise RuntimeError('请先结束当前任务。')
            if self.updates.launch():
                self.app.root.after(150, self.app.quit)
        elif action == 'prepare':
            if 'patch' in payload:
                self.handle_request('save', {'patch': payload['patch']})
            self.app.prepare_model()
        elif action == 'preview': self.app.preview()
        elif action == 'hide': self.hide()
        elif action == 'copy':
            text = payload.get('text', self.app.last_text)
            if not isinstance(text, str) or len(text) > 16000: raise ValueError('Invalid text')
            self.app.result.text = text
            self.app.copy_result()
        elif action == 'browse_model':
            from tkinter import filedialog
            path = filedialog.askdirectory(title='选择本地模型目录')
            return {'ok': True, 'path': path or ''}
        elif action == 'quit': self.app.root.after(150, self.app.quit)
        else: raise ValueError('Unknown action')
        return self.snapshot()

    def handle(self, request):
        action, payload, reply = request
        try: reply.put(self.handle_request(action, payload))
        except Exception as exc:
            reply.put({'ok': False, 'error': str(exc) if isinstance(exc, (RuntimeError, ValueError)) else 'Operation failed'})

    def owns_process(self, pid):
        return self.process is not None and self.process.poll() is None and pid == self.process.pid

    def windows(self):
        if not self.process or self.process.poll() is not None: return []
        handles = []
        callback_type = C.WINFUNCTYPE(W.BOOL, W.HWND, C.c_ssize_t)
        @callback_type
        def visit(hwnd, _):
            pid = W.DWORD()
            user32.GetWindowThreadProcessId(hwnd, C.byref(pid))
            bind(user32, 'GetWindow', W.HWND, W.HWND, W.UINT)
            if pid.value == self.process.pid and not user32.GetWindow(hwnd, 4):
                if bind(user32, 'GetPropW', W.HANDLE, W.HWND, W.LPCWSTR)(hwnd, 'XiaolingSettings'):
                    handles.append(hwnd)
            return True
        bind(user32, 'EnumWindows', W.BOOL, callback_type, C.c_ssize_t)(visit, 0)
        return handles

    def show(self):
        if self.smoke: return
        if self.process and self.process.poll() is None:
            for hwnd in self.windows():
                user32.ShowWindow(hwnd, 9)
                user32.SetForegroundWindow(hwnd)
            return
        executable = Path(__file__).with_name('host') / 'Settings.exe'
        if not executable.exists():
            self.app.status.set('设置窗口文件缺失。')
            return
        self.process = subprocess.Popen([str(executable), self.base_url, self.token],
            cwd=str(executable.parent), creationflags=subprocess.CREATE_NO_WINDOW)

    def hide(self):
        for hwnd in self.windows(): user32.ShowWindow(hwnd, 0)

    def close(self):
        for hwnd in self.windows(): user32.PostMessageW(hwnd, 0x10, 0, 0)
        self.server.shutdown()
        self.server.server_close()
