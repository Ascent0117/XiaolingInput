import ctypes as C
import http.server
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import native
from native import RightAltState, Recorder, WAVEHDR, Target, text_inputs, send_text
from engines import ConfigStore, Settings, Recognizer
from capsule import render_frame
from desktop_ui import DesktopUI, ResultBuffer


class LiveInputTests(unittest.TestCase):
    def paused(self, phrases, release_in_silence):
        from dictation import LiveSession
        results = iter(phrases)
        output = []
        live = LiveSession(lambda _: next(results), output.append, bytes)
        for i in range(len(phrases)):
            live.chunks.put((bytes(24000), .04))
            if i+1<len(phrases) or release_in_silence:
                for _ in range(3):
                    live.chunks.put((bytes(24000), 0))
        live.finish()
        return ''.join(output)

    def test_pause_is_not_sentence_end(self):
        self.assertEqual(self.paused(['帮我。','，把明天，','的会议改到周五。'],False),
                         '帮我把明天的会议改到周五。')

    def test_release_after_silence(self):
        self.assertEqual(self.paused(['你，','有空吗？'],True),'你有空吗？')
        self.assertEqual(self.paused(['你好','世界'],True),'你好世界')

    def test_repeated_marks(self):
        from dictation import apply_punctuation
        self.assertEqual(apply_punctuation('价格，，是3.14元，。','full'),'价格，是3.14元。')

    def test_continuous_speech_before_release_and_no_duplicate_tail(self):
        from dictation import LiveSession
        first = threading.Event()
        typed = threading.Event()
        pieces = []
        drafts = iter(['明天下午。', '明天下午三点。'])
        def preview(wav):
            first.set()
            return next(drafts)
        def publish(text, continuation):
            pieces.append((text, continuation))
            typed.set()
        live = LiveSession(lambda wav: '明天下午三点开会。', publish, bytes, preview)
        live.chunks.put((bytes(24000), .08))
        self.assertTrue(first.wait(2))
        live.chunks.put((bytes(19200), .08))
        self.assertTrue(typed.wait(2))
        self.assertEqual(pieces, [('明天下午',False)])
        live.finish()
        self.assertEqual(pieces[-1], ('三点开会。',True))
        self.assertEqual(len(pieces),2)

    def test_reserved_right_alt_does_not_block_typing(self):
        target = Target(10,20,1)
        with patch.object(native.user32,'GetAsyncKeyState',side_effect=lambda key: 0x8000 if key in (0x12,0xA5) else 0), patch.object(native,'current_target',return_value=target), patch.object(native.user32,'SendInput',return_value=4) as send:
            send_text('测试',target,held_alt=True)
            send.assert_called_once()


class KeyboardTests(unittest.TestCase):
    def test_right_alt_repeat_and_left_alt(self):
        key = RightAltState()
        self.assertEqual(key.feed(0xA4, 0, 0x104), (False, None))
        self.assertEqual(key.feed(0xA5, 1, 0x104), (True, 'alt_down'))
        self.assertEqual(key.feed(0xA5, 1, 0x104), (True, None))
        self.assertEqual(key.feed(0xA5, 0x81, 0x105), (True, 'alt_up'))
        self.assertFalse(key.down)

    def test_ignore_injected_events_and_identify_extended_alt(self):
        key = RightAltState()
        self.assertEqual(key.feed(0xA5, 0x11, 0x104), (False, None))
        self.assertEqual(key.feed(0x12, 1, 0x104), (True, 'alt_down'))
        self.assertEqual(key.feed(0x12, 0x81, 0x105), (True, 'alt_up'))

    def test_alt_enter_suppresses_both_releases_and_repeats(self):
        key = RightAltState()
        self.assertEqual(key.feed(0x0D,0,0x100),(False,None))
        self.assertEqual(key.feed(0xA5,1,0x104),(True,'alt_down'))
        self.assertEqual(key.feed(0x0D,0,0x100),(True,'retry'))
        self.assertEqual(key.feed(0x0D,0,0x100),(True,None))
        self.assertEqual(key.feed(0xA5,0x81,0x105),(True,None))
        self.assertEqual(key.feed(0x0D,0x80,0x101),(True,None))

    def test_translate_either_release_order(self):
        for first, second in [(0xA5,77),(77,0xA5)]:
            key = RightAltState()
            self.assertEqual(key.feed(77,0,0x100),(False,None))
            key.feed(0xA5,1,0x104)
            self.assertEqual(key.feed(77,0,0x100),(True,'translate'))
            self.assertEqual(key.feed(77,0,0x100),(True,None))
            self.assertEqual(key.feed(first,0x81,0x101),(True,'translate_end'))
            self.assertEqual(key.feed(second,0x81,0x101),(True,None))

    def test_english_marks_in_chinese(self):
        from dictation import apply_punctuation
        self.assertEqual(apply_punctuation('你好, 价格是3.14元吗?', 'full'), '你好，价格是3.14元吗？')
        self.assertEqual(apply_punctuation('网址是https://example.com/path, 你好!', 'omit'), '网址是https://example.com/path，你好')
        self.assertEqual(apply_punctuation('今天, 明天.', 'spaces'), '今天 明天')

    def test_preferred_chinese_preserves_japanese(self):
        from engines import speech_language
        self.assertEqual(speech_language('ja',.46,[('ja',.46),('zh',.45)],'zh'),'ja')

    def test_utf16_chinese_emoji_and_no_enter(self):
        events = text_inputs('中文😀\n')
        self.assertEqual(len(events), 10)
        self.assertEqual([event.ki.wScan for event in events[::2]], [0x4E2D, 0x6587, 0xD83D, 0xDE00, 10])
        self.assertTrue(all(event.ki.wVk == 0 for event in events))
        self.assertEqual([event.ki.dwFlags for event in events[:2]], [4, 6])
        self.assertEqual(C.sizeof(native.INPUT), 40 if C.sizeof(C.c_void_p) == 8 else 28)

    def test_no_input_when_target_changes(self):
        with patch.object(native.user32, 'GetAsyncKeyState', return_value=0), \
             patch.object(native, 'current_target', return_value=Target(10, 21, 1)), \
             patch.object(native.user32, 'SendInput') as send:
            with self.assertRaisesRegex(RuntimeError, '光标或窗口'):
                send_text('测试', Target(10, 20, 1))
            send.assert_not_called()

    def test_partial_injection_is_reported(self):
        target = Target(10, 20, 1)
        with patch.object(native.user32, 'GetAsyncKeyState', return_value=0), \
             patch.object(native, 'current_target', return_value=target), \
             patch.object(native.user32, 'SendInput', return_value=2):
            with self.assertRaisesRegex(RuntimeError, '2/4'):
                send_text('测试', target)


class AudioTests(unittest.TestCase):
    def test_pcm_level_and_recording_limit(self):
        recorder = Recorder(max_seconds=1)
        raw = struct.pack('<' + 'h' * 16000, *([8192] * 16000))
        buf = C.create_string_buffer(raw)
        header = WAVEHDR(lpData=C.addressof(buf), dwBytesRecorded=len(raw))
        recorder.consume(header)
        self.assertGreater(recorder.level, .5)
        recorder.consume(header)
        self.assertEqual(recorder.samples, 16000)
        self.assertEqual(len(b''.join(recorder.parts)), 32000)


class StorageTests(unittest.TestCase):
    def test_windows_protected_key_roundtrip(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('VOICEBRIDGE_TEST_TMP')) as directory:
            store = ConfigStore(directory)
            settings = Settings(api_key='test-secret-never-send')
            store.save(settings)
            self.assertNotIn('test-secret-never-send', store.path.read_text())
            self.assertEqual(store.load(), settings)

    def test_old_key_cannot_cross_providers(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ConfigStore(directory)
            store.path.write_text(json.dumps(dict(engine='cloud', cloud_url='https://example.org',
                                                 protected_api_key='NOT_A_DASHSCOPE_KEY')))
            result = store.load()
            self.assertEqual(result.engine, 'local')
            self.assertEqual(result.api_key, '')
            self.assertFalse(hasattr(result, 'cloud_url'))

    def test_missing_key_never_uploads(self):
        with patch('engines.urllib.request.build_opener') as opener:
            with self.assertRaises(ValueError):
                Recognizer('.').cloud(b'RIFF', Settings(engine='cloud'))
            opener.assert_not_called()


class Stub(http.server.BaseHTTPRequestHandler):
    received = None
    hits = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        type(self).received = (dict(self.headers), body)
        type(self).hits.append(self.path)
        if self.path == '/unauthorized':
            self.send_error(401)
            return
        if self.path == '/redirect':
            self.send_response(307)
            self.send_header('Location', '/forbidden')
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'choices':[{'message':{'content':'中文测试'}}]} if self.path == '/ok' else {'bad': True}).encode())

    def log_message(self, *args):
        pass


class CloudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Stub)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def request(self, path):
        with patch('engines.DASHSCOPE_URL', f'http://127.0.0.1:{self.server.server_port}/{path}'):
            return Recognizer('.').cloud(b'RIFF', Settings(engine='cloud', api_key='fake-key'))

    def test_dashscope_http(self):
        self.assertEqual(self.request('ok'), '中文测试')
        headers, body = Stub.received
        self.assertEqual(headers['Authorization'], 'Bearer fake-key')
        payload = json.loads(body)
        self.assertEqual(payload['model'], 'qwen3-asr-flash')
        self.assertNotIn('language', payload['asr_options'])
        self.assertEqual(payload['messages'][0]['content'][0]['input_audio']['data'],
                         'data:audio/wav;base64,UklGRg==')

    def test_redirect_is_not_followed(self):
        with self.assertRaisesRegex(RuntimeError, '307'):
            self.request('redirect')
        self.assertNotIn('/forbidden', Stub.hits)

    def test_malformed_response(self):
        with self.assertRaisesRegex(RuntimeError, '转写文本'):
            self.request('bad')

    def test_invalid_key(self):
        with self.assertRaisesRegex(RuntimeError, '北京地域'):
            self.request('unauthorized')


class RenderTests(unittest.TestCase):
    def test_capsule_transparency_and_states(self):
        quiet = render_frame(level=0)
        loud = render_frame(level=1, clock=.4)
        self.assertEqual(quiet.size, (240, 112))
        self.assertEqual(quiet.getpixel((0, 0))[3], 0)
        self.assertNotEqual(quiet.tobytes(), loud.tobytes())
        for phase in ('processing', 'done', 'error'):
            self.assertIsNotNone(render_frame(phase=phase).getbbox())
        self.assertIsNone(render_frame(progress=0).getbbox())

    def test_native_capsule_adapts_to_both_appearances(self):
        light = render_frame(theme='light', palette='blue')
        dark = render_frame(theme='dark', palette='blue')
        self.assertNotEqual(light.tobytes(), dark.tobytes())


class Value:
    def __init__(self, value): self.value = value
    def set(self, value): self.value = value
    def get(self): return self.value


class PreferencesTests(unittest.TestCase):
    def make_ui(self):
        ui = object.__new__(DesktopUI)
        settings = Settings(api_key='fake-secret')
        ui.app = SimpleNamespace(settings=settings, state='idle', desktop=None, model_task={},
            status=Value('ready'), result=ResultBuffer(),
            vars={key: Value(value) for key, value in vars(settings).items()},
            capsule=SimpleNamespace(set_style=lambda *_: None),
            store=SimpleNamespace(save=lambda *_: None))
        return ui

    def test_snapshot_never_returns_api_key(self):
        ui = self.make_ui()
        with patch('desktop_ui.autostart_enabled', return_value=False):
            result = ui.snapshot()
        self.assertNotIn('api_key', result['settings'])
        self.assertTrue(result['settings']['has_api_key'])

    def test_theme_change_never_changes_windows_startup(self):
        ui = self.make_ui()
        with patch('desktop_ui.autostart_enabled', return_value=False), patch('desktop_ui.set_autostart') as startup:
            ui.handle_request('save', {'patch': {'theme_mode': 'dark', 'palette': 'blue'}})
            startup.assert_not_called()
        self.assertEqual(ui.app.settings.palette, 'blue')

    def test_startup_rolls_back_if_saving_fails(self):
        ui = self.make_ui()
        ui.app.store.save = lambda *_: (_ for _ in ()).throw(OSError('test failure'))
        with patch('desktop_ui.autostart_enabled', return_value=False), patch('desktop_ui.set_autostart') as startup:
            with self.assertRaises(OSError):
                ui.handle_request('save', {'patch': {'autostart': True}})
        self.assertEqual([call.args[0] for call in startup.call_args_list], [True, False])
        self.assertFalse(ui.app.settings.autostart)

    def test_speech_settings_blocked_during_recording_theme_allowed(self):
        ui = self.make_ui()
        ui.app.state = 'recording'
        with patch('desktop_ui.autostart_enabled', return_value=False):
            with self.assertRaises(RuntimeError):
                ui.handle_request('save', {'patch': {'engine': 'cloud'}})
            ui.handle_request('save', {'patch': {'theme_mode': 'light'}})
        self.assertEqual(ui.app.settings.engine, 'local')

    def test_empty_cloud_configuration_can_be_saved_but_not_used(self):
        settings = Settings(engine='cloud')
        settings.validate(require_service=False)
        with self.assertRaises(ValueError): settings.validate()


class EngineTests(unittest.TestCase):
    def test_translation_checks_spoken_hours(self):
        from engines import _clock_digits, translate_text
        self.assertEqual(_clock_digits('两点、十点、十一点、二十三时'), '2点、10点、11点、23时')
        self.assertEqual(_clock_digits('下午一点，慢一点'), '下午1点，慢一点')
        with patch('engines.local_editor') as editor:
            create = editor.return_value.create_chat_completion
            create.return_value = {'choices':[{'finish_reason':'stop','message':{'content':'Um 8 Uhr.'}}]}
            with self.assertRaisesRegex(RuntimeError, '时间'):
                translate_text('九点见。','de')
            create.return_value = {'choices':[{'finish_reason':'stop','message':{'content':'Um 9 Uhr.'}}]}
            self.assertEqual(translate_text('九点见。','de'), 'Um 9 Uhr.')

    def test_translation_targets(self):
        from engines import TRANSLATION_LANGUAGES, translate_text
        with tempfile.TemporaryDirectory() as directory, patch('engines.local_editor') as editor:
            store = ConfigStore(directory)
            create = editor.return_value.create_chat_completion
            create.return_value = {'choices': [{'finish_reason':'stop','message':{'content':'ok'}}]}
            for target, name in TRANSLATION_LANGUAGES.items():
                store.save(Settings(translation_target=target))
                self.assertEqual(store.load().translation_target, target)
                self.assertEqual(translate_text('早上好', target), 'ok')
                self.assertIn(name, create.call_args.kwargs['messages'][0]['content'])
            with self.assertRaises(ValueError):
                Settings(translation_target='system').validate()

    def test_install_defaults_to_qwen(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ConfigStore(directory)
            self.assertEqual(store.load().local_model, 'qwen3-asr')
            store.save(Settings(local_model='small', ai_clean=True))
            with patch('engines.qwen_ready',return_value=True), patch('engines.model_root',return_value=Path(directory)):
                self.assertEqual(store.load().local_model,'qwen3-asr')
                self.assertFalse(store.load().ai_clean)

    def test_local_never_downloads_implicitly(self):
        with patch('faster_whisper.WhisperModel') as model:
            model.return_value.detect_language.return_value = ('zh', .99, [('zh', .99)])
            model.return_value.transcribe.return_value = (iter([SimpleNamespace(text='中文')]), None)
            recognizer = Recognizer('.')
            audio = io.BytesIO()
            with wave.open(audio, 'wb') as recording:
                recording.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                recording.writeframes(struct.pack('<hh', 16384, -16384))
            self.assertEqual(recognizer.transcribe(audio.getvalue(), Settings(local_model='small')), '中文')
            self.assertEqual(model.return_value.transcribe.call_args.args[0].tolist(), [.5, -.5])
            self.assertTrue(model.call_args.kwargs['local_files_only'])

    def test_prepare_explicitly_allows_model_download(self):
        with patch('faster_whisper.WhisperModel') as model, patch('model_download.fetch_model', return_value='cached') as fetch:
            Recognizer('.').warmup(Settings(local_model='tiny'))
            fetch.assert_called_once()
            self.assertEqual(model.call_args.args[0], 'cached')
            self.assertTrue(model.call_args.kwargs['local_files_only'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
