"""FastDM engine: multi-segment HTTP downloads + yt-dlp video downloads."""
import json, os, re, shutil, sys, threading, time, uuid
from urllib.parse import urlparse, unquote
import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
VIDEO_SITES = ("youtube.com", "youtu.be", "vimeo.com", "facebook.com", "fb.watch",
               "instagram.com", "tiktok.com", "twitter.com", "x.com", "dailymotion.com",
               "twitch.tv", "reddit.com", "soundcloud.com", "bilibili.com", "streamable.com")
FORMATS = ["Best", "1080p", "720p", "480p", "360p", "Audio MP3"]
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".fastdm")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")


def find_ffmpeg():
    """Return the folder holding ffmpeg (PATH, or next to FastDM.exe), else None."""
    if shutil.which("ffmpeg"):
        return ""
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False)
                           else os.path.abspath(__file__))
    for name in ("ffmpeg.exe", "ffmpeg"):
        if os.path.exists(os.path.join(base, name)):
            return base
    return None


CAT_ORDER = ["compressed", "documents", "music", "programs", "video", "images", "other"]
CAT_FOLDERS = {"compressed": "Compressed", "documents": "Documents", "music": "Music",
               "programs": "Programs", "video": "Video", "images": "Images", "other": "General"}
_EXT = {
    "compressed": "zip rar 7z gz tar bz2 xz iso cab tgz",
    "documents": "pdf doc docx xls xlsx ppt pptx txt rtf epub odt csv mobi",
    "music": "mp3 m4a wav flac aac ogg wma opus",
    "programs": "exe msi apk dmg deb rpm appx bat",
    "video": "mp4 mkv avi mov webm flv wmv ts m4v 3gp mpg mpeg",
    "images": "jpg jpeg png gif webp bmp svg ico tiff heic",
}
_EXT_MAP = {x: c for c, v in _EXT.items() for x in v.split()}


def category_of(filename):
    return _EXT_MAP.get(os.path.splitext(filename or "")[1].lstrip(".").lower(), "other")


def task_category(t):
    if t.kind == "video":
        return "music" if t.fmt == "Audio MP3" else "video"
    return category_of(t.filename)


class NotAFile(Exception):
    """URL is a web page (HTML), not a direct file -> try yt-dlp."""


def is_video_site(url):
    host = urlparse(url).netloc.lower().split(":")[0]
    return any(host == d or host.endswith("." + d) for d in VIDEO_SITES)


def safe_name(n):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", n).strip(" .") or "download"


def unique_path(folder, name):
    base, ext = os.path.splitext(name)
    p, i = os.path.join(folder, name), 1
    while os.path.exists(p) or os.path.exists(p + ".part0"):
        p = os.path.join(folder, f"{base} ({i}){ext}")
        i += 1
    return p


class BaseTask:
    kind = "base"

    def __init__(self, url, folder, filename="", fmt="Best", segments=8,
                 headers=None, id=None, status="Queued", total=0, start_at=0):
        self.id = id or uuid.uuid4().hex[:12]
        self.url, self.folder, self.filename = url, folder, filename
        self.fmt, self.segments = fmt, int(segments)
        self.headers = headers or {}
        self.status, self.total = status, total
        self.downloaded, self.speed, self.error = 0, 0.0, ""
        self._stop = threading.Event()
        self._thread = None
        self.on_fallback = None
        self.start_at = start_at

    @property
    def active(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.active and self._stop.is_set():
            self._thread.join(3)
        if self.active or self.status == "Done":
            return
        self._stop.clear()
        self.status, self.error = "Downloading", ""
        self._thread = threading.Thread(target=self._wrap, daemon=True)
        self._thread.start()

    def pause(self):
        if self.active:
            self._stop.set()
            self.status = "Pausing..."
        elif self.status != "Done":
            self.start_at = 0
            self.status = "Paused"

    def _wrap(self):
        try:
            self._run()
        except NotAFile:
            if self.on_fallback:
                self.on_fallback(self)
        except Exception as e:
            if self._stop.is_set():
                self.status = "Paused"
            else:
                self.status, self.error = "Error", str(e)
        self.speed = 0

    def delete_files(self):
        pass

    def to_dict(self):
        h = {k: v for k, v in self.headers.items() if k.lower() != "cookie"}
        return dict(kind=self.kind, id=self.id, url=self.url, folder=self.folder,
                    filename=self.filename, fmt=self.fmt, segments=self.segments,
                    headers=h, status=self.status, total=self.total, start_at=self.start_at)


class FileTask(BaseTask):
    kind = "file"
    base = None
    organize = False
    _raw_name = ""

    def _hdrs(self, extra=None):
        h = dict(self.headers)
        h.setdefault("User-Agent", UA)
        h.update(extra or {})
        return h

    def _part(self, i):
        return os.path.join(self.folder, f"{self.filename}.part{i}")

    def _probe(self):
        with requests.get(self.url, headers=self._hdrs({"Range": "bytes=0-0"}),
                          stream=True, timeout=20, allow_redirects=True) as r:
            if r.status_code != 416:
                r.raise_for_status()
            if "text/html" in r.headers.get("Content-Type", "").lower():
                raise NotAFile()
            cr = r.headers.get("Content-Range", "")
            if r.status_code == 206 and cr.split("/")[-1].isdigit():
                self.total, self.resumable = int(cr.split("/")[-1]), True
            else:
                self.total, self.resumable = int(r.headers.get("Content-Length") or 0), False
            if not self.filename:
                self._raw_name = ""
                cd = r.headers.get("Content-Disposition", "")
                m = (re.search(r"filename\*=UTF-8''([^;]+)", cd, re.I)
                     or re.search(r'filename="?([^";]+)"?', cd, re.I))
                name = unquote(m.group(1)) if m else unquote(os.path.basename(urlparse(r.url).path))
                self._raw_name = safe_name(name or "download")

    def _sum(self, n):
        s = 0
        for i in range(n):
            p = self._part(i)
            if os.path.exists(p):
                s += os.path.getsize(p)
        return s

    def _segment(self, idx, start, end):
        part = self._part(idx)
        for attempt in range(6):
            if self._stop.is_set():
                return
            try:
                have = os.path.getsize(part) if os.path.exists(part) else 0
                if end is not None:
                    if start + have > end:
                        return
                    hdr = self._hdrs({"Range": f"bytes={start + have}-{end}"})
                    mode = "ab" if have else "wb"
                else:
                    hdr, mode = self._hdrs(), "wb"
                with requests.get(self.url, headers=hdr, stream=True, timeout=20) as r:
                    r.raise_for_status()
                    if end is not None and r.status_code != 206:
                        raise IOError("Server ignored Range request")
                    with open(part, mode) as f:
                        for chunk in r.iter_content(65536):
                            if self._stop.is_set():
                                return
                            f.write(chunk)
                return
            except Exception as e:
                self.error = str(e)
                time.sleep(min(2 * (attempt + 1), 8))

    def _run(self):
        os.makedirs(self.folder, exist_ok=True)
        self.status = "Connecting"
        self._probe()
        if not self.filename:   # first run: choose category folder, then a unique name
            if self.organize and self.base:
                self.folder = os.path.join(self.base, CAT_FOLDERS[category_of(self._raw_name)])
            os.makedirs(self.folder, exist_ok=True)
            self.filename = os.path.basename(unique_path(self.folder, self._raw_name))
        self.status = "Downloading"
        n = self.segments if (self.resumable and self.total >= 2 * 1024 * 1024) else 1
        ranges = []
        if self.resumable:
            size = self.total // n
            for i in range(n):
                ranges.append((i * size, self.total - 1 if i == n - 1 else (i + 1) * size - 1))
        else:
            ranges.append((0, None))
        threads = [threading.Thread(target=self._segment, args=(i, a, b), daemon=True)
                   for i, (a, b) in enumerate(ranges)]
        for t in threads:
            t.start()
        last_t, last_b = time.time(), self._sum(n)
        while any(t.is_alive() for t in threads):
            time.sleep(0.5)
            now, cur = time.time(), self._sum(n)
            inst = (cur - last_b) / max(now - last_t, 0.001)
            self.speed = inst if not self.speed else 0.6 * self.speed + 0.4 * inst
            self.downloaded, last_t, last_b = cur, now, cur
        self.downloaded = self._sum(n)
        if self._stop.is_set():
            self.status = "Paused"
            return
        for i, (a, b) in enumerate(ranges):
            size = os.path.getsize(self._part(i)) if os.path.exists(self._part(i)) else 0
            want = (b - a + 1) if b is not None else (self.total or size)
            if size != want or size == 0:
                raise IOError(self.error or "Download incomplete")
        self.status = "Merging"
        final = os.path.join(self.folder, self.filename)
        tmp = final + ".merging"
        with open(tmp, "wb") as out:
            for i in range(n):
                with open(self._part(i), "rb") as p:
                    shutil.copyfileobj(p, out, 1024 * 1024)
        if os.path.exists(final):
            final = unique_path(self.folder, self.filename)
            self.filename = os.path.basename(final)
        os.replace(tmp, final)
        for i in range(n):
            os.remove(self._part(i))
        self.total = self.downloaded = os.path.getsize(final)
        self.status = "Done"

    def delete_files(self):
        if not self.filename:
            return
        for i in range(32):
            p = self._part(i)
            if os.path.exists(p):
                try: os.remove(p)
                except OSError: pass


class VideoTask(BaseTask):
    kind = "video"

    def _format(self, has_ff):
        m = re.match(r"(\d+)p", self.fmt)
        if m:
            h = m.group(1)
            return (f"bestvideo[height<={h}]+bestaudio/best[height<={h}]" if has_ff
                    else f"best[height<={h}]/best")
        if self.fmt == "Audio MP3":
            return "bestaudio/best"
        return "bestvideo*+bestaudio/best" if has_ff else "best"

    def _run(self):
        import yt_dlp

        class Stop(Exception):
            pass

        ff_dir = find_ffmpeg()
        has_ff = ff_dir is not None
        state = {"t": time.time()}

        def hook(d):
            if self._stop.is_set():
                raise Stop()
            info = d.get("info_dict") or {}
            if info.get("title"):
                self.filename = info["title"]
            if d["status"] == "downloading":
                self.total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                self.downloaded = d.get("downloaded_bytes") or 0
                self.speed = d.get("speed") or 0
            elif d["status"] == "finished":
                self.status = "Processing"

        os.makedirs(self.folder, exist_ok=True)
        opts = {"format": self._format(has_ff),
                "outtmpl": os.path.join(self.folder, "%(title).150B.%(ext)s"),
                "noplaylist": True, "continuedl": True, "retries": 10,
                "concurrent_fragment_downloads": 8, "quiet": True, "no_warnings": True,
                "progress_hooks": [hook], "restrictfilenames": False}
        if has_ff:
            if ff_dir:
                opts["ffmpeg_location"] = ff_dir
            opts["merge_output_format"] = "mp4"
            if self.fmt == "Audio MP3":
                opts["postprocessors"] = [{"key": "FFmpegExtractAudio",
                                           "preferredcodec": "mp3", "preferredquality": "192"}]
        self.status = "Downloading"
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(self.url, download=True)
                rd = (info.get("requested_downloads") or [{}])[0]
                fp = rd.get("filepath") or ydl.prepare_filename(info)
                self.filename = os.path.basename(fp)
        except Exception:
            if self._stop.is_set():
                self.status = "Paused"
                return
            raise
        self.downloaded = self.total = self.total or self.downloaded
        self.status = "Done"


class Manager:
    def __init__(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        self.lock = threading.RLock()
        self.tasks = []
        self.settings = {"folder": os.path.join(os.path.expanduser("~"), "Downloads"),
                         "segments": 8, "organize": True, "lang": "ar"}
        self._load()

    def _load(self):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            return
        self.settings.update(cfg.get("settings", {}))
        for d in cfg.get("tasks", []):
            cls = VideoTask if d.get("kind") == "video" else FileTask
            t = cls(d["url"], d["folder"], d.get("filename", ""), d.get("fmt", "Best"),
                    d.get("segments", 8), d.get("headers"), d.get("id"),
                    "Done" if d.get("status") == "Done" else
                    ("Scheduled" if d.get("start_at") else "Paused"),
                    d.get("total", 0), d.get("start_at", 0))
            if t.status == "Done":
                t.downloaded = t.total
            t.on_fallback = self._fallback
            self.tasks.append(t)

    def save(self):
        with self.lock:
            data = {"settings": self.settings, "tasks": [t.to_dict() for t in self.tasks]}
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def add(self, url, fmt="Best", headers=None, video=False, start=True, start_at=0):
        url = url.strip()
        if not re.match(r"^https?://", url, re.I):
            raise ValueError("Invalid URL")
        base, seg = self.settings["folder"], self.settings["segments"]
        org = self.settings.get("organize", True)
        if video or is_video_site(url):
            sub = CAT_FOLDERS["music" if fmt == "Audio MP3" else "video"]
            t = VideoTask(url, os.path.join(base, sub) if org else base, fmt=fmt, segments=seg)
        else:
            t = FileTask(url, base, segments=seg, headers=headers)
            t.base, t.organize = base, org
        t.on_fallback = self._fallback
        with self.lock:
            self.tasks.append(t)
        if start_at and start_at > time.time():
            t.start_at, t.status = start_at, "Scheduled"
        elif start:
            t.start()
        self.save()
        return t

    def check_schedule(self):
        now = time.time()
        for t in list(self.tasks):
            if t.status == "Scheduled" and t.start_at and now >= t.start_at:
                t.start_at = 0
                t.start()

    def _fallback(self, old):
        base = self.settings["folder"]
        folder = os.path.join(base, CAT_FOLDERS["video"]) if self.settings.get("organize", True) else base
        new = VideoTask(old.url, folder, fmt="Best", id=old.id)
        with self.lock:
            if old in self.tasks:
                self.tasks[self.tasks.index(old)] = new
        new.start()

    def remove(self, t, delete_files=False):
        t.pause()
        if delete_files:
            t.delete_files()
        with self.lock:
            if t in self.tasks:
                self.tasks.remove(t)
        self.save()
