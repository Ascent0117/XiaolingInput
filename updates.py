"""Manual stable-release checks. No local settings or credentials leave the PC."""
import hashlib
import http.client
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import urllib.request
from urllib.parse import urlsplit

VERSION = "1.0"
REPO = "Ascent0117/XiaolingInput"
LATEST = f"https://github.com/{REPO}/releases/latest/download/"


def version_tuple(tag):
    if not re.fullmatch(r"v?[0-9]+(?:[.][0-9]+){1,3}", tag):
        raise ValueError("Invalid release tag")
    parts = tuple(map(int, tag.lstrip("v").split(".")))
    return parts + (0,) * (4 - len(parts))


def installer(manifest):
    # GitHub resolves latest to the stable release. Only accept our exact
    # installer naming convention, never an arbitrary URL from the manifest.
    matches = re.findall(
        r"^([0-9a-fA-F]{64})[ \t]+(Xiaoling-([0-9]+(?:[.][0-9]+){1,3})-Setup-x64[.]exe)\r?$",
        manifest, re.MULTILINE)
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous installer checksum")
    digest, name, version = matches[0]
    if version_tuple(version) <= version_tuple(VERSION):
        return None
    return name, LATEST + name, digest.lower()


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "XiaolingInput/" + VERSION})
    response = urllib.request.urlopen(request, timeout=20)
    target = urlsplit(response.geturl())
    if target.scheme != "https" or target.hostname not in {
        "api.github.com", "github.com", "release-assets.githubusercontent.com",
        "objects.githubusercontent.com", "github-releases.githubusercontent.com"
    }:
        response.close()
        raise ValueError("Unexpected download location")
    return response


def valid(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


class Updates:
    def __init__(self, folder):
        self.folder = Path(folder) / "updates"
        self.state = {"phase": "idle", "current": VERSION}
        self.ready = None

    def set(self, phase, percent=0):
        self.state = {"phase": phase, "current": VERSION, "percent": percent}

    def start(self):
        # Calls originate on the application's single UI thread.
        if self.state["phase"] in ("checking", "download", "verify", "installing"):
            return
        self.set("checking")
        threading.Thread(target=self.check, daemon=True, name="UpdateDownload").start()

    def check(self):
        try:
            with fetch(LATEST + "SHA256SUMS.txt") as response:
                item = installer(response.read(65536).decode("utf-8-sig"))
            if not item:
                self.set("current")
                return
            name, url, digest = item
            self.folder.mkdir(parents=True, exist_ok=True)
            path = self.folder / name
            size = path.stat().st_size if path.exists() else 0
            if not valid(path, size, digest):
                size = self.download(url, path, digest)
            self.ready = path, size, digest
            self.set("ready", 100)
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            self.set("error")

    def download(self, url, path, digest):
        self.set("download")
        tmp = None
        try:
            with fetch(url) as response, tempfile.NamedTemporaryFile(
                dir=self.folder, suffix=".part", delete=False
            ) as out:
                tmp = Path(out.name)
                size = int(response.headers.get("Content-Length", 0))
                if not 0 < size < 2**31:
                    raise ValueError("Invalid installer length")
                count = 0
                while chunk := response.read(128 * 1024):
                    count += len(chunk)
                    if count > size:
                        raise ValueError("Unexpected length")
                    out.write(chunk)
                    self.set("download", min(99, count * 100 // size))
            self.set("verify", 100)
            if not valid(tmp, size, digest):
                raise ValueError("Invalid installer")
            tmp.replace(path)
            return size
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

    def launch(self):
        if self.state["phase"] != "ready" or not self.ready:
            return False
        path, size, digest = self.ready
        try:
            if valid(path, size, digest):
                subprocess.Popen([str(path)], cwd=str(self.folder))
                self.set("installing", 100)
                return True
        except OSError:
            pass
        self.set("error")
        return False
