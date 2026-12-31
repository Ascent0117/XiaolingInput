"""Formatting and phrase-wise dictation. Input is 16 kHz mono PCM."""
import io
from difflib import SequenceMatcher
from os.path import commonprefix
import queue
import re
import threading
import wave

_MARKS = r'[，。！？；：、…,.!?;:]+'
_TERMINAL = r'[。！？!?…་।؟｡．.]+'
_QUOTES = '"\'”’」』）》】'


def chinese_marks(text):
    if not re.search(r'[\u3400-\u9fff]', text) or re.search(r'[\u3040-\u30ff]', text):
        return text
    protected = re.compile(r'https?://[^\s，。！？\u3400-\u9fff]+|[\w.+-]+@[\w.-]+\.\w+|[a-zA-Z0-9_]+(?:[.:,][a-zA-Z0-9_]+)+')
    values = []
    def hold(match):
        value = match.group().rstrip('.,!?;:')
        values.append(value)
        return chr(0xe000 + len(values)) + match.group()[len(value):]
    text = protected.sub(hold, text)
    text = text.translate(str.maketrans(',.!?;:()', '，。！？；：（）'))
    text = re.sub(r'([，。！？；：]) +', r'\1', text)
    text = re.sub(r'[，。！？；：、]{2,}', lambda m: m.group()[-1], text)
    for i, value in enumerate(values, 1):
        text = text.replace(chr(0xe000+i), value)
    return text


def simplify_chinese(text):
    if not re.search(r'[\u3400-\u9fff]',text) or re.search(r'[\u3040-\u30ff\uac00-\ud7af]',text):
        return text
    import ctypes
    convert = ctypes.windll.kernel32.LCMapStringW
    size = convert(0x804, 0x02000000, text, -1, None, 0)
    if size:
        output = ctypes.create_unicode_buffer(size)
        if convert(0x804, 0x02000000, text, -1, output, size):
            return output.value
    return text


def apply_punctuation(text, mode):
    text = text.strip()
    if not text:
        return ''
    if mode == 'spaces':
        # Keep punctuation inside numbers, URLs and email addresses intact.
        tokens = re.split(r'(https?://[^\s，。！？]+|[\w.+-]+@[\w.-]+\.\w+|\d+(?:[.,:]\d+)+)', text)
        for i in range(0, len(tokens), 2):
            tokens[i] = re.sub(_MARKS, ' ', tokens[i])
        return re.sub(r'[^\S\n]+', ' ', ''.join(tokens)).strip()
    text = chinese_marks(text)
    tail = len(text.rstrip(_QUOTES))
    main, closing = text[:tail], text[tail:]
    if mode == 'omit':
        return re.sub(_TERMINAL + '$', '', main) + closing
    if main and not re.search(_TERMINAL + '$', main) and main[-1].isalnum():
        stop = '。' if re.search(r'[\u3040-\u30ff\u3400-\u9fff]', main) else '.'
        return main + stop + closing
    return text


def join_phrase(previous, phrase, mode):
    if not previous or not phrase:
        return phrase
    latin = previous[-1].isascii() and phrase[0].isascii() and phrase[0].isalnum()
    return (' ' if mode == 'spaces' or latin else '') + phrase


def uncommitted_tail(sent, text):
    """Align revisions without ever deleting characters in the target app."""
    if text.startswith(sent):
        return text[len(sent):]
    if not text or sent.startswith(text):
        return ''
    # Punctuation and digit formatting can change when more context arrives.
    blocks = SequenceMatcher(None, sent, text, autojunk=False).get_matching_blocks()
    anchors = [m for m in blocks if m.size and m.a+m.size == len(sent)]
    if anchors:
        anchor = anchors[-1]
        return text[anchor.b+anchor.size:]
    return text[len(sent):]


class LiveSession:
    """One consumer keeps capture responsive and commits each audio interval once."""
    def __init__(self, recognize, publish, clean_pcm, preview=None):
        self.recognize = recognize
        self.preview = preview
        self.previous = self.sent = ''
        self.ending = ''
        self.stopping = threading.Event()
        self.publish = publish
        self.clean_pcm = clean_pcm
        self.chunks = queue.Queue()
        self.cancelled = threading.Event()
        self.worker = threading.Thread(target=self.run, daemon=True, name='LiveDictation')
        self.error = None
        self.worker.start()

    def run(self):
        pending = bytearray()
        quiet_samples = 0
        peak = .01
        levels = []
        next_preview = 24000
        max_bytes = 320000 if self.preview else 96000
        try:
            while not self.cancelled.is_set():
                frame = self.chunks.get()
                if frame is None:
                    if pending and quiet_samples*2 < len(pending):
                        self.commit(pending, final=True)
                    if self.ending and not self.cancelled.is_set():
                        self.emit(self.ending, True)
                    return
                pcm, rms = frame
                pending.extend(pcm)
                peak = max(rms, peak*.985)
                quiet = rms < max(.0016,min(.008,peak*.1))
                quiet_samples = quiet_samples + len(pcm)//2 if quiet else 0
                levels.append((len(pending),rms))
                if len(pending)>=24000 and quiet_samples>=10400:
                    if quiet_samples*2 < len(pending):
                        self.commit(pending)
                    pending.clear()
                    levels.clear()
                    quiet_samples=0
                    next_preview = 24000
                elif len(pending)>=max_bytes:
                    # Split at the quietest 96 ms near the end, keeping all trailing audio.
                    candidates = [(levels[i][0],sum(item[1] for item in levels[i-1:i+2]))
                                  for i in range(1,len(levels)-1) if max_bytes*.7<=levels[i][0]<=max_bytes-3200]
                    cut = min(candidates,key=lambda pair:pair[1])[0] if candidates else len(pending)
                    self.commit(pending[:cut])
                    del pending[:cut]
                    quiet_samples = min(quiet_samples, len(pending)//2)
                    levels = [(offset-cut,r) for offset,r in levels if offset>cut]
                    next_preview = 24000
                elif (self.preview and len(pending)>=next_preview and not self.stopping.is_set()
                      and self.chunks.empty() and quiet_samples<3200 and max(r for _,r in levels)>.002):
                    self.commit(pending, partial=True)
                    next_preview = len(pending) + 19200
        except Exception as exc:
            self.error = exc

    def emit(self, text, continuation):
        if self.preview:
            self.publish(text, continuation)
        else:
            self.publish(text)

    def commit(self, pcm, partial=False, final=False):
        if len(pcm) < 3200 or self.cancelled.is_set():
            return
        out = io.BytesIO()
        with wave.open(out, 'wb') as wav:
            wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            wav.writeframes(self.clean_pcm(pcm))
        continuation = bool(self.sent)
        if partial:
            text = re.sub('^' + _MARKS, '', self.preview(out.getvalue())).lstrip()
            stable = commonprefix((self.previous, text))
            self.previous = text
            # Don't emit a provisional full stop or a fragment of a Latin word.
            stable = re.sub(r'[，。！？、,.!?;:；：…\s]+$', '', stable)
            if len(stable)<len(text) and text[len(stable)].isascii() and text[len(stable)].isalnum():
                stable = re.sub(r'[a-zA-Z0-9]+$', '', stable).rstrip()
            if len(stable)<=len(self.sent) or not stable.startswith(self.sent):
                return
            addition = stable[len(self.sent):]
            self.sent = stable
        else:
            text = self.recognize(out.getvalue()) or self.previous
            text = re.sub('^' + _MARKS, '', text).lstrip()
            addition = uncommitted_tail(self.sent, text)
        if addition and not self.cancelled.is_set():
            # A VAD or duration boundary is not a sentence boundary. Hold its
            # punctuation until release, or discard it when speech continues.
            self.ending = ''
            if not final:
                tail = re.search(_MARKS + '$', addition)
                if tail:
                    self.ending = tail.group()
                    addition = addition[:tail.start()]
            if addition:
                self.emit(addition, continuation)
        if not partial:
            self.sent = self.previous = ''

    def finish(self):
        self.stopping.set()
        self.chunks.put(None)
        self.worker.join()
        if self.error:
            raise self.error

    def cancel(self):
        self.cancelled.set()
        self.chunks.put(None)
