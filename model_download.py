from pathlib import Path
from threading import Lock


def fetch_model(name, cache_dir, report):
    from faster_whisper.utils import _MODELS
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError
    from huggingface_hub.utils import tqdm

    repo = _MODELS.get(name, name)
    patterns = ["model.bin", "config.json", "tokenizer.json", "preprocessor_config.json", "vocabulary.*"]
    options = dict(repo_id=repo, allow_patterns=patterns, cache_dir=cache_dir)
    try:
        cached = Path(snapshot_download(**options, local_files_only=True))
        if all((cached / f).is_file() for f in patterns[:3]) and any(cached.glob("vocabulary.*")):
            return str(cached)
    except LocalEntryNotFoundError:
        pass

    class QuietBar(tqdm):
        def __init__(self, *args, **kwargs):
            kwargs["disable"] = True
            super().__init__(*args, **kwargs)

    plan = snapshot_download(**options, dry_run=True, tqdm_class=QuietBar)
    if not plan or not any(f.filename == "model.bin" for f in plan):
        raise ValueError("模型缺少 model.bin")
    total = sum(f.file_size for f in plan) if all(f.file_size is not None for f in plan) else 0
    received = sum(f.file_size or 0 for f in plan if not f.will_download)
    lock = Lock()
    previous = None

    def advance(delta):
        nonlocal received, previous
        with lock:
            received += delta
            percent = min(99, int(100 * received / total)) if total else -1
            if percent != previous:
                previous = percent
                report("download", percent)

    class DownloadBar(QuietBar):
        def __init__(self, *args, **kwargs):
            self.tracks_bytes = kwargs.get("name") == "huggingface_hub.snapshot_download"
            super().__init__(*args, **kwargs)

        def update(self, n=1):
            if self.tracks_bytes and n:
                advance(n)
            return super().update(n)

    advance(0)
    return snapshot_download(**options, revision=plan[0].commit_hash, tqdm_class=DownloadBar)
