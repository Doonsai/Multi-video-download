import ipaddress
import os
import re
import shutil
import socket
import tempfile
import threading
import time
import uuid
from urllib.parse import urlparse

import yt_dlp
from flask import Flask, jsonify, render_template, request, send_file
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# ---------------------------------------------------------------- config
MAX_DURATION = 60 * 60            # refuse videos longer than 1 hour
MAX_FILESIZE = 500 * 1024 * 1024  # refuse files larger than 500 MB
FILE_TTL = 15 * 60                # delete prepared files after 15 minutes
MAX_CONCURRENT = 3                # simultaneous downloads on the server
TMP_ROOT = os.path.join(tempfile.gettempdir(), "clipdrop")

app = Flask(__name__)
limiter = Limiter(get_remote_address, app=app, storage_uri="memory://")

os.makedirs(TMP_ROOT, exist_ok=True)
slots = threading.BoundedSemaphore(MAX_CONCURRENT)
jobs = {}  # token -> {"dir", "path", "name", "created"}
jobs_lock = threading.Lock()

# ---------------------------------------------------------------- helpers
def is_public_url(url):
    """Allow only http(s) links that point to public internet hosts."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        for info in socket.getaddrinfo(parsed.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if (ip.is_private or ip.is_loopback or ip.is_link_local
                    or ip.is_reserved or ip.is_multicast):
                return False
        return True
    except Exception:
        return False


def format_for(quality):
    """Return (yt-dlp format string, extra options) for a quality choice."""
    if quality == "audio":
        return "bestaudio/best", {
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }]
        }
    if quality in ("1080", "720", "480"):
        h = int(quality)
        return (f"bv*[height<={h}]+ba/b[height<={h}]/b",
                {"merge_output_format": "mp4"})
    return "bv*+ba/b", {"merge_output_format": "mp4"}


def discard(token):
    with jobs_lock:
        job = jobs.pop(token, None)
    if job:
        shutil.rmtree(job["dir"], ignore_errors=True)


def sweep():
    """Remove prepared files that have expired."""
    now = time.time()
    with jobs_lock:
        stale = [t for t, j in jobs.items() if now - j["created"] > FILE_TTL]
    for t in stale:
        discard(t)


def clean_name(title):
    name = re.sub(r"[^\w\- ]+", "", title or "").strip()[:80]
    return name or "video"


def json_error(message, code):
    return jsonify({"error": message}), code


# ---------------------------------------------------------------- routes
@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/info")
@limiter.limit("20 per minute")
def info():
    url = ((request.get_json(silent=True) or {}).get("url") or "").strip()
    if not is_public_url(url):
        return json_error("Please paste a valid public link.", 400)

    opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
            "skip_download": True, "socket_timeout": 20}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            data = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError:
        return json_error(
            "Could not read that link. It may be private or unsupported.", 422)
    except Exception:
        return json_error("Something went wrong. Please try again.", 500)

    return jsonify({
        "title": data.get("title"),
        "thumbnail": data.get("thumbnail"),
        "uploader": data.get("uploader"),
        "duration": data.get("duration"),
        "site": data.get("extractor_key"),
    })


@app.post("/api/prepare")
@limiter.limit("6 per minute")
def prepare():
    """Download the video to a temp folder and return a one-time file link."""
    body = request.get_json(silent=True) or {}
    url = (body.get("url") or "").strip()
    quality = body.get("quality") or "best"
    if not is_public_url(url) or quality not in ("best", "1080", "720", "480", "audio"):
        return json_error("Bad request.", 400)

    sweep()
    if not slots.acquire(blocking=False):
        return json_error("The server is busy. Please try again in a minute.", 503)

    workdir = tempfile.mkdtemp(dir=TMP_ROOT)
    try:
        fmt, extra = format_for(quality)
        opts = {
            "quiet": True, "no_warnings": True, "noplaylist": True,
            "format": fmt,
            "outtmpl": os.path.join(workdir, "%(id).60s.%(ext)s"),
            "restrictfilenames": True,
            "max_filesize": MAX_FILESIZE,
            "socket_timeout": 20,
            "match_filter": yt_dlp.utils.match_filter_func(
                f"!is_live & duration <=? {MAX_DURATION}"),
            **extra,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            data = ydl.extract_info(url, download=True)

        files = [f for f in os.listdir(workdir)
                 if not f.endswith((".part", ".ytdl", ".temp"))]
        if not files:
            raise ValueError("skipped")
        files.sort(key=lambda f: os.path.getsize(os.path.join(workdir, f)),
                   reverse=True)
        path = os.path.join(workdir, files[0])
        ext = os.path.splitext(path)[1]

        token = uuid.uuid4().hex
        with jobs_lock:
            jobs[token] = {"dir": workdir, "path": path,
                           "name": clean_name(data.get("title")) + ext,
                           "created": time.time()}
        return jsonify({"download_url": f"/api/file/{token}"})

    except ValueError:
        shutil.rmtree(workdir, ignore_errors=True)
        return json_error(
            "That video is too long, too large, or a live stream.", 422)
    except yt_dlp.utils.DownloadError:
        shutil.rmtree(workdir, ignore_errors=True)
        return json_error("Could not download that video.", 422)
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        return json_error("Something went wrong. Please try again.", 500)
    finally:
        slots.release()


@app.get("/api/file/<token>")
def file(token):
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        return json_error("Not found.", 404)
    with jobs_lock:
        job = jobs.get(token)
    if not job or not os.path.exists(job["path"]):
        return json_error("This download has expired. Please try again.", 404)

    response = send_file(job["path"], as_attachment=True,
                         download_name=job["name"])
    response.call_on_close(lambda: discard(token))  # one download per link
    return response


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
