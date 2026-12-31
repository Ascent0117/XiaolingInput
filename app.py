from __future__ import annotations

import ctypes
import os
from pathlib import Path
from dataclasses import replace
import queue
import sys
import threading
import time
import tkinter as tk
import json
from tkinter import filedialog
from desktop_ui import DesktopUI, ResultBuffer

from engines import Settings, ConfigStore, Recognizer
from inference import Inference
from dictation import simplify_chinese, LiveSession, apply_punctuation, join_phrase
from native import prepare_pcm
from native import DesktopEvents, Recorder, current_target, send_text
from capsule import Capsule

APP_NAME = '小聆输入法 · Xiaoling Input'


class App:
    def __init__(self, root, store=None, smoke=False):
        self.root = root
        self.events = queue.Queue()
        self.store = store or ConfigStore()
        self.startup_error = ''
        try:
            self.settings = self.store.load()
        except Exception:
            self.settings = Settings()
            self.startup_error = '旧设置未能读取，请重新保存设置和密钥。'
        self.recognizer = Inference(self.store.directory / 'models')
        self.model_task = {}
        self.state = 'idle'
        self.recorder = None
        self.target = None
        self.last_text = ''
        self.live = None
        self.ai_warning = ''
        self.job = 0
        self.pending_alt = None
        self.chord_started = False
        self.translating = False
        self.cancelled = False
        self.stop_after_start = False
        self.delivery_count = 0
        self.closed = False
        self.desktop = None
        self.root.title(APP_NAME)
        self.root.geometry('760x790')
        self.root.minsize(680, 730)
        self.root.configure(bg='#10151e')
        self.root.protocol('WM_DELETE_WINDOW', self.minimize)
        self.make_ui()
        self.capsule = Capsule(root, lambda: self.recorder.level if self.recorder else 0)
        if not smoke:
            self.desktop = DesktopEvents(self.events)
            self.desktop.start()
            if not self.desktop.ready.wait(3):
                self.startup_error = '右 Alt 快捷键启动超时，请重新启动。'
            elif self.desktop.error:
                self.startup_error = self.desktop.error
        if self.startup_error:
            self.status.set(self.startup_error)
        self.ui = DesktopUI(self, smoke=smoke)
        self.capsule.set_style(self.settings.theme_mode, self.settings.palette, self.settings.capsule_size)
        if not smoke and '--background' not in sys.argv:
            self.root.after(0, self.ui.show)
        self.root.after(20, self.pump)
        if not smoke:
            self.preload_live()

    def preload_live(self):
        settings = self.settings
        if not settings.live_input or settings.engine != 'local':
            return
        worker = self.recognizer
        def load():
            try:
                worker.run(settings, b'')
            except RuntimeError:
                # Recording retries through the normal error-reporting path.
                return
        threading.Thread(target=load, name='LivePreload', daemon=True).start()

    def make_ui(self):
        self.root.withdraw()
        self.status = tk.StringVar(value='就绪')
        self.vars = {key: (tk.BooleanVar(value=value) if isinstance(value, bool) else tk.IntVar(value=value) if isinstance(value, int) else tk.StringVar(value=value))
                     for key, value in vars(self.settings).items()}
        self.result = ResultBuffer()

    def browse_model(self):
        path = filedialog.askdirectory(title='选择 faster-whisper / CTranslate2 模型目录')
        if path:
            self.vars['local_model'].set(path)

    def read_settings(self):
        return Settings(**{key: variable.get().strip() if isinstance(variable.get(), str) else variable.get() for key, variable in self.vars.items()})

    def save(self):
        if self.state != 'idle':
            self.status.set('任务进行中，完成后再保存设置。')
            return False
        try:
            settings = self.read_settings()
            self.store.save(settings)
            self.settings = settings
            self.status.set('已保存 · 点击目标输入框，按右 Alt 开始。')
            return True
        except Exception as exc:
            self.status.set(str(exc))
            return False

    def prepare_model(self):
        if self.state != 'idle':
            raise RuntimeError('请先结束当前任务。')
        self.state = 'preparing'
        self.capsule.hide()
        settings = self.settings
        self.model_task = dict(model=settings.local_model, device=settings.local_device,
                               phase='checking', percent=-1)
        def progress(phase, percent):
            self.events.put(('model_progress', (phase, percent)))
        def run():
            try:
                self.recognizer.run(settings, None, progress)
                self.events.put(('prepared', None))
            except Exception as exc:
                self.events.put(('prepare_error', self.friendly_error(exc)))
        threading.Thread(target=run, daemon=True, name='ModelPreparation').start()

    @staticmethod
    def friendly_error(exc):
        if isinstance(exc, ImportError):
            return '缺少本地识别依赖，请运行 install-local.cmd；便携版请检查文件是否完整。'
        if isinstance(exc, RuntimeError):
            return str(exc)[:700]
        return '任务失败（' + type(exc).__name__ + '）。请检查模型、网络连接或服务配置后重试。'

    def start_recording(self, target, translate=False):
        from engines import editor_ready
        if self.state != 'idle':
            return
        if translate and not editor_ready():
            self.status.set('尚未安装翻译组件，请重新运行安装程序并勾选「翻译与净化」。')
            return
        if not target.window or (target.process == os.getpid() or self.ui.owns_process(target.process)):
            self.status.set('请先点击其他软件的输入框，再按右 Alt。')
            return
        try:
            self.settings.validate()
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.job += 1
        self.delivery_count += 1
        job = self.job
        self.cancelled = False
        self.stop_after_start = False
        self.target = target
        self.translating = translate
        self.record_settings = Settings(**vars(self.settings))
        if self.settings.engine == 'local' and self.settings.local_model in ('tiny','base','small','medium','large-v3-turbo'):
            from desktop_ui import installed_models
            installed = installed_models(self.store.directory)
            if self.settings.local_model not in installed and 'qwen3-asr' in installed:
                self.record_settings.local_model = 'qwen3-asr'
                self.record_settings.local_device = 'cpu'
                self.status.set('所选模型尚未下载，暂用千问。')
        self.state = 'starting'
        self.recorder = Recorder()
        recorder = self.recorder
        self.ai_warning = ''
        self.live_blocked = False
        self.live_text = ''
        self.live = None
        worker = self.recognizer
        if self.record_settings.live_input and not translate:
            settings = self.record_settings
            preview = None
            if settings.engine == 'local':
                draft = replace(settings, ai_clean=False)
                def preview(wav):
                    return self.process_audio(wav, draft, worker, job)

            def publish(text, continuation=False):
                self.events.put(('phrase', (job, text, continuation)))

            self.live = LiveSession(lambda wav: self.process_audio(wav, settings, worker, job),
                                    publish, prepare_pcm, preview)
            recorder.live_queue = self.live.chunks
        self.started_at = time.monotonic()
        self.capsule.show('recording')
        self.status.set('正在打开麦克风……')
        def run():
            try:
                recorder.start()
                self.events.put(('started', job))
            except Exception as exc:
                self.events.put(('job_error', (job, self.friendly_error(exc))))
        threading.Thread(target=run, daemon=True, name='RecordingStart').start()

    def process_audio(self, wav, settings, worker, job, translate=False):
        text, warning = worker.run(settings, wav, translate=translate)
        if job == self.job and warning:
            self.ai_warning = warning
        if not translate or settings.translation_target == 'zh':
            text = simplify_chinese(text)
        return apply_punctuation(text, settings.punctuation)

    def expire(self, job):
        if self.job != job or self.state != 'recognizing':
            return
        self.job += 1
        if self.live:
            self.live.cancel()
        self.recognizer.close()
        self.recognizer = Inference(self.store.directory / 'models')
        self.live = self.recorder = None
        self.state = 'idle'
        self.status.set('处理超时，已结束本次识别。')
        self.capsule.hide()

    def finish_recording(self):
        if self.state == 'starting':
            self.stop_after_start = True
            return
        if self.state != 'recording':
            return
        self.state = 'recognizing'
        self.capsule.show('processing')
        self.status.set('正在识别……')
        job, recorder, settings = self.job, self.recorder, self.record_settings
        worker, live, translate = self.recognizer, self.live, self.translating
        self.root.after(settings.timeout * 1000, lambda: self.expire(job))
        def run():
            try:
                wav, duration = recorder.stop()
                if live:
                    live.finish()
                    self.events.put(('live_done', job))
                    return
                if duration < .18 or self.cancelled:
                    self.events.put(('recognized', (job, '')))
                    return
                text = self.process_audio(wav, settings, worker, job, translate)
                self.events.put(('recognized', (job, text)))
            except Exception as exc:
                self.events.put(('job_error', (job, self.friendly_error(exc))))
        threading.Thread(target=run, daemon=True, name='Recognition').start()

    def deliver(self, target):
        if not self.last_text or self.state != 'idle':
            return
        if not target.window or (target.process == os.getpid() or self.ui.owns_process(target.process)):
            self.status.set('请把光标放到目标输入框，再按 右 Alt + 回车。')
            return
        text = self.last_text
        self.state = 'injecting'
        def run():
            try:
                send_text(text, target)
                self.events.put(('delivered', None))
            except Exception as exc:
                self.events.put(('delivery_error', self.friendly_error(exc)))
        threading.Thread(target=run, daemon=True, name='UnicodeInput').start()

    def after_hide(self, delay):
        self.delivery_count += 1
        ticket = self.delivery_count
        def hide():
            if ticket == self.delivery_count and self.state == 'idle':
                self.capsule.hide()
        self.root.after(delay, hide)

    def begin_hold(self, target):
        if self.pending_alt is target and self.state == 'idle':
            self.chord_started = True
            self.start_recording(target)

    def handle(self, action, data):
        if action == 'ui_request':
            self.ui.handle(data)
        elif action == 'alt_down':
            self.chord_started = False
            self.pending_alt = data
            if self.settings.interaction == 'hold' and self.state == 'idle':
                self.begin_hold(data)
        elif action == 'translate':
            self.pending_alt = None
            if self.state == 'idle':
                self.start_recording(data, translate=True)
            elif self.chord_started and self.state in ('starting','recording'):
                self.translating = True
                if self.live:
                    self.live.cancel()
                    self.live = None
                    self.recorder.live_queue = None
        elif action == 'translate_end':
            if getattr(self, 'translating', False):
                self.finish_recording()
        elif action == 'alt_up':
            target, self.pending_alt = self.pending_alt, None
            if self.settings.interaction == 'hold':
                self.finish_recording()
            elif target and self.state == 'idle':
                self.start_recording(target)
            elif self.state in ('recording', 'starting'):
                self.finish_recording()
        elif action == 'started' and data == self.job:
            self.state = 'recording'
            self.status.set('正在录音 · ' + ('再按右 Alt 结束' if self.settings.interaction == 'toggle' else '松开右 Alt 结束'))
            if self.stop_after_start:
                self.finish_recording()
        elif action == 'phrase':
            job, phrase, continuation = data
            if job != self.job or self.cancelled or self.translating:
                return
            addition = phrase if continuation else join_phrase(self.live_text, phrase, self.record_settings.punctuation)
            self.live_text += addition
            self.last_text = self.result.text = self.live_text
            if not self.live_blocked:
                try:
                    send_text(addition, self.target, held_alt=self.record_settings.interaction == 'hold')
                except RuntimeError as exc:
                    self.live_blocked = True
                    self.status.set(str(exc))
        elif action == 'live_done' and data == self.job:
            self.state = 'idle'
            self.recorder = self.live = None
            if self.live_blocked:
                self.status.set('输入位置已变化，可按右 Alt + 回车补输。')
            else:
                self.status.set(self.ai_warning or ('已输入' if self.live_text else '没有识别到语音。'))
            self.capsule.show('error' if self.live_blocked else 'done')
            self.after_hide(700)
        elif action == 'recognized':
            job, text = data
            if job != self.job:
                return
            self.state = 'idle'
            self.recorder = None
            if self.cancelled:
                self.status.set('本次已取消。')
                self.capsule.hide()
                return
            if not text:
                self.status.set('没有识别到有效语音，请重试。')
                self.capsule.hide()
                return
            self.last_text = text
            self.result.delete('1.0', 'end')
            self.result.insert('1.0', text)
            self.deliver(self.target)
        elif action == 'delivered':
            self.state = 'idle'
            self.status.set(self.ai_warning or '已输入')
            self.capsule.show('done')
            self.after_hide(620)
        elif action in ('delivery_error', 'job_error'):
            if action == 'job_error':
                job, data = data
                if job != self.job:
                    return
                if self.live:
                    self.live.cancel()
                    self.live = None
                self.recorder = None
            self.state = 'idle'
            self.status.set(data)
            self.capsule.show('error')
            self.after_hide(1800)
        elif action == 'model_progress':
            self.model_task.update(phase=data[0], percent=data[1])
        elif action in ('prepared', 'prepare_error'):
            self.state = 'idle'
            ready = action == 'prepared'
            self.model_task.update(phase='ready' if ready else 'error', percent=100 if ready else -1)
        elif action == 'retry':
            self.pending_alt = None
            if self.chord_started and self.state in ('recording','starting'):
                self.job += 1
                self.recorder.stop_event.set()
                if self.live:
                    self.live.cancel()
                self.live = self.recorder = None
                self.state = 'idle'
                self.capsule.hide()
            self.last_text = self.result.get('1.0', 'end-1c').strip()
            self.deliver(data)
        elif action == 'show':
            self.show()
        elif action == 'pause' and self.desktop:
            if self.state != 'idle':
                self.status.set('请先结束当前任务，再暂停快捷键。')
                return
            self.desktop.enabled = not self.desktop.enabled
            self.status.set('右 Alt 快捷键已恢复。' if self.desktop.enabled else '右 Alt 快捷键已暂停，可以正常使用右 Alt。')
        elif action == 'notice':
            self.status.set(data)
        elif action == 'quit':
            self.quit()

    def pump(self):
        if self.closed:
            return
        for _ in range(50):
            try:
                action, data = self.events.get_nowait()
            except queue.Empty:
                break
            self.handle(action, data)
            if self.closed:
                return
        if self.live and self.live.error and self.state == 'recording':
            self.finish_recording()
        if self.live and self.state in ('recording', 'recognizing') and current_target() != self.target:
            self.live_blocked = True
        if self.state == 'recording' and self.recorder and self.recorder.finished:
            self.finish_recording()
        self.root.after(20, self.pump)

    def cancel(self):
        if self.state in ('starting', 'recording', 'recognizing'):
            self.cancelled = True
            if self.live:
                self.live.cancel()
            self.finish_recording()
            self.status.set('本次已取消，正在结束任务……')
            self.capsule.hide()

    def preview(self):
        if self.state != 'idle':
            return
        self.capsule.show('preview')
        self.after_hide(2200)

    def copy_result(self):
        text = self.result.get('1.0', 'end-1c')
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.status.set('结果已复制到剪贴板。')

    def minimize(self):
        self.ui.hide()

    def show(self):
        self.ui.show()

    def quit(self):
        self.closed = True
        self.recognizer.close()
        if self.live:
            self.live.cancel()
        self.cancelled = True
        if self.recorder:
            self.recorder.stop_event.set()
        if self.desktop:
            self.desktop.close()
            self.desktop.join(timeout=1)
        self.ui.close()
        self.capsule.close()
        self.root.destroy()


def main():
    if '--diagnose' in sys.argv:
        report_path = Path(sys.argv[sys.argv.index('--diagnose') + 1])
        os.environ.setdefault('HF_HOME', str(report_path.parent / 'hf-cache'))
        try:
            import numpy as np
            import av
            import ctranslate2
            import faster_whisper
            from faster_whisper.vad import get_vad_model
            probabilities = get_vad_model()(np.zeros(16384, dtype=np.float32))
            report = {'ok': True, 'cpu_types': sorted(ctranslate2.get_supported_compute_types('cpu')),
                      'vad_frames': len(probabilities), 'host_exists': Path(__file__).with_name('host').joinpath('Settings.exe').is_file()}
            if '--diagnose-local' in sys.argv:
                store = ConfigStore()
                options = store.load()
                options.engine = 'local'
                if '--test-model' in sys.argv:
                    options.local_model = sys.argv[sys.argv.index('--test-model') + 1]
                from engines import editor_ready
                options.ai_clean = editor_ready()
                worker = Inference(store.directory / 'models')
                audio = Path(sys.argv[sys.argv.index('--diagnose-local') + 1]).read_bytes()
                report['local'] = []
                for _ in range(2):
                    start = time.monotonic()
                    text, warning = worker.run(options, audio)
                    report['local'].append([text, warning, time.monotonic()-start])
                if '--translation-test' in sys.argv:
                    options.ai_clean = False
                    options.language = 'zh'
                    options.translation_target = 'en'
                    report['translation'] = worker.run(options, audio, translate=True)
                worker.close()
            if '--diagnose-wav' in sys.argv:
                fixture = Path(sys.argv[sys.argv.index('--diagnose-wav') + 1])
                report['transcript'] = Recognizer(report_path.parent / 'models').transcribe(fixture.read_bytes(), Settings())
        except Exception as exc:
            report = {'ok': False, 'error': type(exc).__name__ + ': ' + str(exc)}
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
    smoke = '--smoke-test' in sys.argv
    mutex = None
    if not smoke:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        kernel.CreateMutexW.restype = ctypes.c_void_p
        mutex = kernel.CreateMutexW(None, False, 'Local\\VoiceBridge_SingleInstance_v1')
        if ctypes.get_last_error() == 183:
            ctypes.windll.user32.MessageBoxW(None, '小聆输入法已经在运行，请从系统托盘打开。', APP_NAME, 0x40)
            return
    root = tk.Tk()
    root.withdraw()
    app = App(root, store=ConfigStore(Path(sys.argv[sys.argv.index('--smoke-test') + 1])) if smoke else None, smoke=smoke)
    if smoke:
        app.preview()
        root.after(3000, app.quit)
    root.mainloop()
    if mutex:
        ctypes.windll.kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        ctypes.windll.kernel32.CloseHandle(mutex)


if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    main()
