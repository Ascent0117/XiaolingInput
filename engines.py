"""Interchangeable local and Alibaba Cloud Qwen ASR transcription backends."""
from __future__ import annotations

import base64
import ctypes as C
from ctypes import wintypes as W
from dataclasses import dataclass, asdict
import io
import json
import os
from pathlib import Path
import threading
import sys
import urllib.error
import urllib.request
import wave
import re
import unicodedata

TRANSLATION_LANGUAGES = {
    'en': 'English', 'zh': 'Simplified Chinese', 'ja': 'Japanese',
    'ko': 'Korean', 'fr': 'French', 'de': 'German', 'es': 'Spanish',
    'pt': 'Portuguese', 'ru': 'Russian', 'ar': 'Arabic', 'hi': 'Hindi', 'it': 'Italian',
}


@dataclass
class Settings:
    engine: str = 'local'
    interaction: str = 'toggle'
    local_model: str = 'qwen3-asr'
    local_device: str = 'cpu'
    language: str = 'system'
    translation_target: str = 'en'
    api_key: str = ''
    theme_mode: str = 'system'
    palette: str = 'mint'
    capsule_size: str = 'standard'
    locale: str = 'auto'
    autostart: bool = False
    punctuation: str = 'full'
    live_input: bool = False
    ai_clean: bool = False
    timeout: int = 30

    def validate(self, require_service=True):
        if self.translation_target not in TRANSLATION_LANGUAGES:
            raise ValueError('请选择翻译语言。')
        if self.punctuation not in ('full', 'omit', 'spaces'):
            raise ValueError('标点选项无效。')
        if not all(isinstance(v, bool) for v in (self.ai_clean, self.live_input)):
            raise ValueError('开关状态无效。')
        if self.timeout not in (15,30,60,120):
            raise ValueError('请选择有效的处理时限。')
        if self.capsule_size not in ('compact', 'standard', 'large'):
            raise ValueError('请选择有效的胶囊大小。')
        if self.engine not in ('local', 'cloud') or self.interaction not in ('toggle', 'hold'):
            raise ValueError('请选择识别模式和快捷键模式。')
        if self.local_device not in ('cpu', 'cuda'):
            raise ValueError('本地计算设备应为 cpu 或 cuda。')
        if self.theme_mode not in ('system', 'light', 'dark') or self.palette not in ('mint', 'blue', 'dusk', 'graphite'):
            raise ValueError('请选择有效的主题。')
        if self.locale not in ('auto', 'zh', 'en') or not isinstance(self.autostart, bool):
            raise ValueError('偏好设置无效。')
        if not self.local_model.strip():
            raise ValueError('请填写本地模型名称或目录。')
        if self.language and (len(self.language) > 8 or not self.language.isalpha()):
            raise ValueError('语言填写 zh、en 等代码，留空表示自动检测。')
        if self.engine == 'cloud' and require_service and not self.api_key.strip():
            raise ValueError('尚未配置百炼密钥，请打开「识别 → 云端」。')
        if self.api_key and (not self.api_key.isascii() or not self.api_key.isprintable() or ' ' in self.api_key):
            raise ValueError('请检查百炼密钥格式。')


DASHSCOPE_URL = 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions'


class BLOB(C.Structure):
    _fields_ = [('cbData', W.DWORD), ('pbData', C.POINTER(C.c_ubyte))]


def protect(data, decrypt=False):
    """Use Windows DPAPI; no custom cryptography or plaintext credentials."""
    crypt32 = C.WinDLL('crypt32', use_last_error=True)
    kernel32 = C.WinDLL('kernel32', use_last_error=True)
    buf = (C.c_ubyte * len(data)).from_buffer_copy(data)
    src, dst = BLOB(len(data), buf), BLOB()
    if decrypt:
        fn = crypt32.CryptUnprotectData
        fn.argtypes = [C.POINTER(BLOB), C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p, W.DWORD, C.POINTER(BLOB)]
        ok = fn(C.byref(src), None, None, None, None, 1, C.byref(dst))
    else:
        fn = crypt32.CryptProtectData
        fn.argtypes = [C.POINTER(BLOB), W.LPCWSTR, C.c_void_p, C.c_void_p, C.c_void_p, W.DWORD, C.POINTER(BLOB)]
        ok = fn(C.byref(src), 'VoiceBridge API credential', None, None, None, 1, C.byref(dst))
    if not ok:
        raise OSError('Windows 无法保存或读取密钥。')
    try:
        return C.string_at(dst.pbData, dst.cbData)
    finally:
        kernel32.LocalFree.argtypes = [C.c_void_p]
        kernel32.LocalFree(C.cast(dst.pbData, C.c_void_p))


class ConfigStore:
    def __init__(self, directory=None):
        self.directory = Path(directory or Path(os.environ.get('LOCALAPPDATA', '.')) / 'VoiceBridge')
        self.path = self.directory / 'settings.json'

    def load(self):
        if not self.path.exists():
            return Settings()
        raw = json.loads(self.path.read_text(encoding='utf-8'))
        raw['capsule_size'] = 'standard'
        if 'translation_target' not in raw and raw.get('timeout') == 60:
            raw['timeout'] = 30
        # Never send credentials or audio from a custom endpoint to a different provider.
        if 'cloud_url' in raw or 'cloud_model' in raw or 'protected_api_key' in raw:
            raw['engine'] = 'local'
        secret = raw.pop('protected_dashscope_key', '')
        raw.pop('api_key', None)
        settings = Settings(**{key: value for key, value in raw.items() if key in Settings.__dataclass_fields__})
        if secret:
            settings.api_key = protect(base64.b64decode(secret), decrypt=True).decode('utf-8')
        if settings.local_model == 'small' and qwen_ready() and not (model_root()/'small'/'model.bin').exists():
            from desktop_ui import installed_models
            if 'small' not in installed_models(self.directory):
                settings.local_model = 'qwen3-asr'
        if not editor_ready():
            settings.ai_clean = False
        return settings

    def save(self, settings):
        settings.validate(require_service=False)
        self.directory.mkdir(parents=True, exist_ok=True)
        raw = asdict(settings)
        key = raw.pop('api_key')
        raw['protected_dashscope_key'] = base64.b64encode(protect(key.encode('utf-8'))).decode('ascii') if key else ''
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(self.path)


def preferred_language(value):
    if value != 'system':
        return value
    import locale
    name = locale.windows_locale.get(C.windll.kernel32.GetUserDefaultUILanguage(), '')
    return name.split('_')[0].lower()


def speech_language(detected, best, candidates, preference):
    prior = preferred_language(preference)
    if not prior or best >= .5 or {prior, detected} == {'ja', 'zh'}:
        return detected
    return prior if dict(candidates).get(prior, 0) * 1.08 >= best else detected


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward a voice recording or bearer token to a redirected host.
        return None


def model_root():
    return Path(sys.executable if getattr(sys, 'frozen', False) else __file__).parent / 'models'


def editor_ready():
    return (model_root()/'cleanup'/'qwen.gguf').is_file()


def qwen_ready():
    path = model_root() / 'qwen3-asr'
    return all((path/f).is_file() for f in ('conv_frontend.onnx','encoder.int8.onnx','decoder.int8.onnx',
               'tokenizer/vocab.json','tokenizer/merges.txt','tokenizer/tokenizer_config.json'))


def quiet_boundary(samples, start, end):
    import numpy as np
    frames = samples[start:end]
    power = np.mean(frames[:len(frames)//320*320].reshape(-1,320)**2, axis=1)
    return start + (int(np.argmin(np.convolve(power, np.ones(5), mode='valid'))) + 2)*320


def qwen_text(model, samples):
    import numpy as np
    output = []
    while len(samples):
        count = len(samples)
        if count > 22*16000:
            count = quiet_boundary(samples, 16*16000, 21*16000)
        chunk, samples = samples[:count], samples[count:]
        if len(chunk)<1600 or np.max(np.abs(chunk)) < .001:
            continue
        stream = model.create_stream()
        stream.accept_waveform(16000, np.pad(chunk,(1600,3200)))
        model.decode_stream(stream)
        sentence = stream.result.text.strip()
        if sentence:
            output.append(sentence)
    return ''.join(output)


class Recognizer:
    def __init__(self, model_directory):
        self.model_directory = str(model_directory)
        self.model = None
        self.model_key = None
        self.lock = threading.Lock()

    def prepare(self, settings, progress=None):
        os.environ.setdefault('HF_HOME', str(Path(self.model_directory).parent / 'cache'))
        key = (settings.local_model, settings.local_device)
        if self.model_key != key:
            self.model = None
            self.model_key = None
            model_source = settings.local_model
            if model_source == 'qwen3-asr':
                import sherpa_onnx
                path = model_root()/'qwen3-asr'
                if progress:
                    progress('loading', -1)
                if not qwen_ready():
                    raise RuntimeError('千问模型文件缺失，请重新运行安装程序。')
                self.model = sherpa_onnx.OfflineRecognizer.from_qwen3_asr(
                    conv_frontend=str(path/'conv_frontend.onnx'), encoder=str(path/'encoder.int8.onnx'),
                    decoder=str(path/'decoder.int8.onnx'), tokenizer=str(path/'tokenizer'),
                    num_threads=min(6,os.cpu_count() or 2), max_total_len=1024, max_new_tokens=320)
                self.model_key = key
                return
            from faster_whisper import WhisperModel
            bundled = model_root() / 'small'
            if model_source == 'small' and (bundled / 'model.bin').is_file():
                model_source = str(bundled)
            if progress is not None:
                if not Path(model_source).is_dir():
                    from model_download import fetch_model
                    model_source = fetch_model(model_source, self.model_directory, progress)
                progress('loading', -1)
            model = WhisperModel(model_source, device=settings.local_device,
                compute_type='int8' if settings.local_device == 'cpu' else 'float16',
                download_root=self.model_directory, local_files_only=True)
            self.model, self.model_key = model, key

    def warmup(self, settings, progress=lambda phase, percent: None):
        with self.lock:
            self.prepare(settings, progress)

    def transcribe(self, wav, settings):
        with self.lock:
            if settings.engine == 'cloud':
                return self.cloud(wav, settings)
            try:
                self.prepare(settings)
            except Exception as exc:
                raise RuntimeError('本地模型尚未准备好。请先在设置里点击「下载 / 加载模型」。' +
                                   ('缺少 faster-whisper，请运行安装脚本。' if isinstance(exc, ImportError) else '')) from exc
            import numpy as np
            with wave.open(io.BytesIO(wav), 'rb') as recording:
                if (recording.getnchannels(), recording.getsampwidth(), recording.getframerate()) != (1, 2, 16000):
                    raise ValueError('需要 16 kHz 单声道 PCM 录音。')
                samples = np.frombuffer(recording.readframes(recording.getnframes()), dtype='<i2').astype(np.float32) / 32768
            if not samples.size:
                return ''
            if settings.local_model == 'qwen3-asr':
                return qwen_text(self.model, samples)
            detected, best, candidates = self.model.detect_language(audio=samples)
            language = speech_language(detected, best, candidates, settings.language)
            segments, _ = self.model.transcribe(samples, language=language, task="transcribe",
                vad_filter=True, vad_parameters={"threshold": .28, "speech_pad_ms": 480, "min_silence_duration_ms": 650},
                beam_size=4, temperature=0.0, condition_on_previous_text=False,
                initial_prompt="以下是简体中文的口述内容，包含中文标点。" if language == "zh" else None)
            text = ''.join(segment.text for segment in segments).strip()
            # Retry short, quiet phrases that voice activity detection rejected.
            if not text and 3200 <= samples.size <= 12*16000 and np.max(np.abs(samples)) > .015:
                frames = samples[:samples.size//320*320].reshape(-1,320)
                rms = np.sqrt(np.mean(frames**2, axis=1))
                if np.percentile(rms,90) > max(.004, np.percentile(rms,10)*2):
                    segments, _ = self.model.transcribe(samples, language=language, task='transcribe',
                        vad_filter=False, beam_size=4, temperature=0., condition_on_previous_text=False)
                    text = ''.join(segment.text for segment in segments if segment.no_speech_prob<.75).strip()
            return text

    def cloud(self, wav, settings):
        settings.validate()
        if not settings.api_key:
            raise ValueError('尚未配置百炼密钥。')
        audio = 'data:audio/wav;base64,' + base64.b64encode(wav).decode('ascii')
        payload = {
            'model': 'qwen3-asr-flash',
            'messages': [{'role': 'user', 'content': [
                {'type': 'input_audio', 'input_audio': {'data': audio}}
            ]}],
            'stream': False,
            'asr_options': {'enable_itn': True},
        }
        request = urllib.request.Request(DASHSCOPE_URL, data=json.dumps(payload).encode(),
            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + settings.api_key})
        opener = urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(request, timeout=settings.timeout) as response:
                raw = response.read(2 * 1024 * 1024)
                result = json.loads(raw.decode('utf-8'))
        except urllib.error.HTTPError as exc:
            reasons = {400: '音频格式或请求参数有误', 401: '请检查北京地域的百炼密钥',
                       402: '请检查账户余额', 403: '请检查模型权限和可用额度',
                       429: '请求过于频繁或额度不足，请稍后再试'}
            raise RuntimeError(f'千问识别失败（{exc.code}）' + reasons.get(exc.code, '请稍后再试')) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError('连接百炼失败或超时，请检查网络。') from exc
        except ValueError as exc:
            raise RuntimeError('千问识别失败，响应格式有误。') from exc
        try:
            text = result['choices'][0]['message']['content']
            if isinstance(text, str):
                return text.strip()
        except (KeyError, TypeError, IndexError):
            pass
        raise RuntimeError('千问识别失败，响应缺少转写文本。')


_editor = None


def local_editor():
    global _editor
    from llama_cpp import Llama
    if _editor is None:
        base = Path(sys.executable if getattr(sys, 'frozen', False) else __file__).parent
        _editor = Llama(model_path=str(base/'models'/'cleanup'/'qwen.gguf'),
                        n_ctx=2048, n_threads=6, verbose=False, chat_format='chatml')
    return _editor


def _clock_digits(text):
    """Write spoken Chinese hours as digits so the translation can retain them."""
    digits = '零一二三四五六七八九'
    def hour(match):
        if match[0] == '一' and not text[:match.start()].endswith(('上午','下午','凌晨','中午','晚上','早上')):
            return match[0]  # 一点 and 一时 are also common non-time expressions.
        value = match[0].replace('两', '二')
        if '十' not in value:
            return str(digits.index(value))
        tens, units = value.split('十')
        return str(10 * digits.index(tens or '一') + digits.index(units or '零'))
    return re.sub(r'(?<![零一二三四五六七八九十])(?:[一二]?十[一二三四五六七八九]?|[零一二三四五六七八九两])(?=点|时)', hour, text)


def translate_text(text, target):
    editor = local_editor()
    prompt = f"Translate the following text into {TRANSLATION_LANGUAGES[target]}. Output only the translation. Preserve numbers and names. Do not answer the question."
    if target not in ('zh','en','ja'):
        text = _clock_digits(text)
        prompt += ' Keep all numeric digits unchanged.'
    response = editor.create_chat_completion(messages=[
        {'role':'system','content':prompt},
        {'role':'user','content':text}], temperature=0, max_tokens=1024)
    choice = response['choices'][0]
    result = choice['message']['content'].strip()
    if choice['finish_reason'] != 'stop' or not result:
        raise RuntimeError('翻译未完成，请缩短录音。')
    if target not in ('zh','en','ja'):
        normalized = ''.join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in result)
        hours = re.findall(r'(?<!\d)(\d{1,2})(?=点(?!\d)|时|:\d\d)', text)
        if any(not re.search(r'(?<!\d)0?'+str(int(h))+r'(?!\d)', normalized) for h in hours):
            raise RuntimeError('翻译中的时间无法核对，请分句重试。')
    return result


def clean_transcript(text, settings):
    if not settings.ai_clean or not text.strip():
        return text
    import re
    from difflib import SequenceMatcher
    source = re.sub(r'(^|[，,。 ])(嗯+|呃+|额+)[，, ]*', r'\1', text).strip()
    source = re.sub(r'(?:周|星期)[一二三四五六日天][，, ]*(?:不对|说错了)[，, ]*(?:应该是|是)?(?=(?:周|星期)[一二三四五六日天])', '', source)
    source = re.sub(r'([\u4e00-\u9fff]{2,8})[，, ]+\1(?=[，,。 ])', r'\1', source)
    if not source or len(source)>800:
        return text
    prompt = '你是语音转写校对员。只输出校对后的原文，删除语气词和重复，遇到明确改口只保留更正后的内容，补全标点。保留原语言和原意，禁止回答问题、解释、扩写。'
    result = local_editor().create_chat_completion(messages=[
        {'role':'system','content':prompt},
        {'role':'user','content':'明天周三，不对，周四开会'},
        {'role':'assistant','content':'明天周四开会。'},
        {'role':'user','content':source}],temperature=0,max_tokens=min(900,len(source)*2+24))
    choice=result['choices'][0]
    edited=choice['message']['content'].strip()
    if (choice['finish_reason']!='stop' or len(edited)>len(source)*1.35+3
            or SequenceMatcher(None,source,edited).ratio()<.6
            or re.findall(r'\d+',source)!=re.findall(r'\d+',edited)
            or re.findall(r'不|没|无|别|否|禁止|可能|(?:周|星期)[一二三四五六日天]',source)
            != re.findall(r'不|没|无|别|否|禁止|可能|(?:周|星期)[一二三四五六日天]',edited)):
        return source
    return edited
