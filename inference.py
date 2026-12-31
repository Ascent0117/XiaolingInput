"""A reusable inference process, so a stalled native call can be stopped."""
from dataclasses import replace
import multiprocessing as mp
import os
from pathlib import Path
import sys
import threading
import time

from engines import Recognizer, clean_transcript, translate_text


def serve(pipe, directory):
    if sys.stderr is None:
        sys.stderr = open(os.devnull, 'w')
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w')
    libs = Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'cuda'
    if libs.exists():
        os.environ['PATH'] = str(libs) + os.pathsep + os.environ['PATH']
        dll_handle = os.add_dll_directory(str(libs))
    engine = Recognizer(directory)
    cpu_only = False
    while True:
        try:
            settings, audio, translate = pipe.recv()
        except EOFError:
            return
        try:
            warning = ''
            def report(phase, percent):
                pipe.send(('progress', (phase, percent)))

            def infer(options):
                if audio == b'':
                    engine.prepare(options)
                    return ''
                if audio is None:
                    engine.warmup(options, report)
                    return ''
                return engine.transcribe(audio, options)

            gpu = settings.engine == 'local' and settings.local_device == 'cuda'
            if gpu and not cpu_only:
                try:
                    text = infer(settings)
                except (RuntimeError, OSError) as exc:
                    if not any(word in str(exc).lower() for word in ('cuda','cublas','cudnn','gpu','float16','driver')):
                        raise
                    cpu_only = True
            if gpu and cpu_only:
                warning = '显卡不可用，已切换至 CPU。'
                text = infer(replace(settings, local_device='cpu'))
            elif not gpu:
                text = infer(settings)
            if text and translate:
                text = translate_text(text, settings.translation_target)
            elif text and settings.ai_clean:
                pipe.send(('raw', text))
                try:
                    text = clean_transcript(text, settings)
                except Exception:
                    warning = '本地净化失败，已保留原文。'
            pipe.send(('done', (text, warning)))
        except Exception as exc:
            pipe.send(('error', str(exc)[:350]))


class Inference:
    def __init__(self, directory):
        self.directory = directory
        self.lock = threading.Lock()
        self.process = None
        self.pipe = None
        self.closed = False

    def close(self):
        self.closed = True
        if self.process is not None and self.process.pid and self.process.is_alive():
            self.process.terminate()

    def run(self, settings, audio, report=None, translate=False):
        with self.lock:
            if self.closed:
                raise RuntimeError('任务已结束。')
            if self.process is None or not self.process.is_alive():
                self.pipe, child = mp.Pipe()
                self.process = mp.Process(target=serve, args=(child,self.directory), daemon=True)
                self.process.start()
                child.close()
            raw = ''
            limit = settings.timeout if audio is not None else 180
            deadline = time.monotonic() + limit
            try:
                self.pipe.send((settings, audio, translate))
                while self.pipe.poll(max(0, deadline-time.monotonic())):
                    kind, result = self.pipe.recv()
                    if kind == 'progress':
                        deadline = time.monotonic() + limit
                        report(*result)
                    elif kind == 'raw':
                        raw = result
                    elif kind == 'error':
                        raise RuntimeError('处理失败，' + result)
                    else:
                        return result
            except (EOFError, OSError) as exc:
                if raw:
                    return raw, '净化中断，已保留原文。'
                raise RuntimeError('识别进程已中断，请重试。') from exc
            self.process.terminate()
            self.process.join(1)
            if raw:
                return raw, '净化超时，已保留原文。'
            raise RuntimeError('识别超时，请重试。')
