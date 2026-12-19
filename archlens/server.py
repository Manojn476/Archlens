"""ArchLens local server (Python standard library only).

    python archlens/server.py            -> runs locally
    python archlens/server.py --open     -> also opens the browser

Hosted (ARCHLENS_HOSTED=1, or on Render): listens on 0.0.0.0:$PORT, accepts uploads only,
and the host serves it over HTTPS at its own URL.
"""
import argparse
import io
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
import traceback
import webbrowser
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import analyzer  # noqa: E402
import train  # noqa: E402
from model import LABELS, LayerModel  # noqa: E402

STATIC = os.path.join(HERE, "static")
UPLOADS = os.path.join(HERE, "uploads")
MAX_BODY = 300 * 1024 * 1024  # largest accepted upload request
KEEP_UPLOADS = 8  # older uploaded copies are deleted
# Hosted for the public (ARCHLENS_HOSTED=1, or Render, which sets RENDER): visitors may
# only upload. Analyzing a server path and retraining the shared model stay local-only.
# PORT alone does not count: local launchers set it too.
HOSTED = os.environ.get("ARCHLENS_HOSTED", "1" if os.environ.get("RENDER") else "0").strip().lower() in ("1", "true", "yes")
if HOSTED:
    MAX_BODY = 50 * 1024 * 1024  # a small hosted instance (Render free: 512 MB) runs out of memory on more
LOCAL_ONLY = {"/api/analyze": "Analyzing a folder path", "/api/feedback": "Retraining the model", "/api/retrain": "Retraining the model"}
_lock = threading.Lock()
_model = [None]


# ---- uploads ------------------------------------------------------------------
def safe_rel(path):
    """Normalise an uploaded relative path; None if it tries to escape the workspace."""
    parts = [p for p in str(path).replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or ".." in parts or ":" in parts[0]:
        return None
    return "/".join(parts)


def new_workspace(name):
    os.makedirs(UPLOADS, exist_ok=True)
    old = sorted(d for d in os.listdir(UPLOADS) if os.path.isdir(os.path.join(UPLOADS, d)))
    for d in old[: max(0, len(old) - KEEP_UPLOADS + 1)]:
        shutil.rmtree(os.path.join(UPLOADS, d), ignore_errors=True)
    wid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
    safe = re.sub(r"[^\w.\-]+", "_", os.path.splitext(name)[0] if name.lower().endswith(".zip") else name).strip("._") or "project"
    root = os.path.join(UPLOADS, wid, safe)
    os.makedirs(root)
    return root


def write_into(root, rel, data):
    full = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as fh:
        fh.write(data)


def save_file_list(name, files):
    """files: [{path, content}] read by the browser from a picked or dropped folder."""
    root = new_workspace(name)
    n = 0
    for f in files:
        rel = safe_rel(f.get("path", ""))
        content = f.get("content")
        if not rel or not isinstance(content, str) or not analyzer.wanted(rel):
            continue
        data = content.encode("utf-8")
        if len(data) > analyzer.MAX_BYTES:
            continue
        write_into(root, rel, data)
        n += 1
    return root, n


def save_zip(name, raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError("That file is not a valid ZIP archive")
    infos = [i for i in z.infolist() if not i.is_dir()]
    # a zip of a folder usually has one top-level directory: use it as the project name
    tops = {i.filename.replace("\\", "/").split("/")[0] for i in infos}
    strip = len(tops) == 1 and all("/" in i.filename.replace("\\", "/") for i in infos)
    if strip:
        name = next(iter(tops))
    root = new_workspace(name)
    n = 0
    for info in infos:
        rel = info.filename.replace("\\", "/")
        if strip:
            rel = rel.split("/", 1)[1]
        rel = safe_rel(rel)
        if not rel or not analyzer.wanted(rel) or info.file_size > analyzer.MAX_BYTES:
            continue
        with z.open(info) as fh:
            data = fh.read(analyzer.MAX_BYTES + 1)  # never trust the declared size
        if len(data) > analyzer.MAX_BYTES:
            continue
        write_into(root, rel, data)
        n += 1
        if n >= analyzer.MAX_FILES * 2:
            break
    return root, n


def run_analysis(path):
    data = analyzer.analyze(path, get_model())
    real = os.path.realpath(path)
    data["project"]["uploaded"] = real.startswith(os.path.realpath(UPLOADS) + os.sep)
    return data


def get_model():
    with _lock:
        if _model[0] is None:
            if os.path.isfile(train.MODEL_PATH):
                _model[0] = LayerModel.load(train.MODEL_PATH)
            else:
                print("No trained model yet: training now ...")
                _model[0] = train.train()
        return _model[0]


def retrain():
    m = train.train(verbose=False)
    with _lock:
        _model[0] = m
    return m


def model_info(m):
    return {"labels": m.labels, "meta": m.meta}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=STATIC, **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/model"):
            return self._json(model_info(get_model()))
        if self.path.startswith("/api/config"):
            return self._json({**analyzer.upload_rules(), "hosted": HOSTED, "maxBody": MAX_BODY})
        return super().do_GET()

    def do_POST(self):
        try:
            url = urlparse(self.path)
            if HOSTED and url.path in LOCAL_ONLY:
                return self._json({"error": f"{LOCAL_ONLY[url.path]} is turned off on this hosted version. Use Upload folder or Upload ZIP."}, 403)
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self.close_connection = True  # the unread body cannot be reused
                return self._json({"error": f"Upload is too large (limit {MAX_BODY // 2**20} MB). Remove build output or dependencies first."}, 413)
            raw = self.rfile.read(length) if length else b""
            if url.path == "/api/upload-zip":
                name = (parse_qs(url.query).get("name") or ["project.zip"])[0]
                root, n = save_zip(name, raw)
                if not n:
                    return self._json({"error": "No source files found in that ZIP"}, 400)
                return self._json(run_analysis(root))
            body = json.loads(raw or b"{}")
            if url.path == "/api/upload":
                root, n = save_file_list(str(body.get("name") or "project"), body.get("files") or [])
                if not n:
                    return self._json({"error": "No source files found in the upload"}, 400)
                return self._json(run_analysis(root))
            if url.path == "/api/analyze":
                path = os.path.expanduser(str(body.get("path", "")).strip().strip('"'))
                if not path or not os.path.isdir(path):
                    return self._json({"error": f"Folder not found on the server: {path or '(empty)'}. Use Upload folder or Upload ZIP instead."}, 400)
                return self._json(run_analysis(path))
            if url.path == "/api/feedback":
                root = os.path.realpath(str(body.get("root", "")))
                rel = str(body.get("file", ""))
                label = body.get("label")
                full = os.path.realpath(os.path.join(root, rel))
                if label not in LABELS:
                    return self._json({"error": "Unknown layer"}, 400)
                if not full.startswith(root + os.sep) or not os.path.isfile(full):
                    return self._json({"error": "File is not inside the analyzed project"}, 400)
                with open(full, encoding="utf-8", errors="ignore") as fh:
                    train.add_user_label(root, rel, fh.read(), label)
                return self._json(model_info(retrain()))
            if url.path == "/api/retrain":
                return self._json(model_info(retrain()))
            return self._json({"error": "Not found"}, 404)
        except ValueError as exc:
            return self._json({"error": str(exc)}, 400)
        except Exception as exc:  # surface errors to the UI instead of dropping the connection
            traceback.print_exc()
            return self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)


def main():
    # Hosts such as Render pick the port (PORT) and terminate HTTPS in front of the app, so a
    # hosted server listens on plain HTTP on every interface. Locally it stays on 127.0.0.1.
    hosted = HOSTED
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT") or 8765))
    ap.add_argument("--host", default=os.environ.get("HOST") or ("0.0.0.0" if hosted else "127.0.0.1"))
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args()
    get_model()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{'127.0.0.1' if args.host == '0.0.0.0' else args.host}:{args.port}/"
    print(f"ArchLens listening on {args.host}:{args.port}" if hosted else f"ArchLens running at {url}  (Ctrl+C to stop)", flush=True)
    if HOSTED:
        print("Hosted mode: uploads only; Analyze path and Retrain are turned off.", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
