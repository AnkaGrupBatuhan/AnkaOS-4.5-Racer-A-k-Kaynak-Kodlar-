#!/usr/bin/env python3
"""AnkaOS 4.5 Racer Edition - Cross-platform Web Desktop & Browser Proxy Server."""

import argparse
import gzip
import html as html_lib
import http.server
import io
import json
import mimetypes
import os
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
import zlib
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
ASSETS_DIR = BASE_DIR / "assets"

sys.path.insert(0, str(BASE_DIR / "python"))
import anka_backend as backend  # noqa: E402


def _macos_telemetry() -> dict:
    """Return telemetry on macOS using os.getloadavg and sysctl when /proc is absent."""
    data = backend.get_system_telemetry()
    if sys.platform == "darwin":
        try:
            load1 = os.getloadavg()[0]
            ncpu = os.cpu_count() or 4
            cpu_pct = min(99.0, max(4.0, (load1 / float(ncpu)) * 100.0))
            if backend._TURBO_MODE:
                cpu_pct = min(99.0, cpu_pct + 8.0)
            data["cpu"] = round(cpu_pct, 1)
        except Exception:
            pass
        try:
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=1).strip()
            total_mb = int(int(out) / (1024 * 1024))
            data["ramTotalMb"] = total_mb
            data["ramUsedMb"] = int(total_mb * (data["ramPct"] / 100.0))
        except Exception:
            pass
    return data


def _decompress_body(raw: bytes, encoding: str) -> bytes:
    enc = (encoding or "").lower()
    if "gzip" in enc:
        try:
            return gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
        except Exception:
            return raw
    if "deflate" in enc:
        try:
            return zlib.decompress(raw, -zlib.MAX_WBITS)
        except Exception:
            try:
                return zlib.decompress(raw)
            except Exception:
                return raw
    return raw


def rewrite_html_for_browser(raw_html: str, target_url: str) -> str:
    """Rewrite HTML so links and forms stay inside /browse?url=... while assets load from origin."""
    parsed = urllib.parse.urlparse(target_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    cleaned = re.sub(
        r'<meta[^>]+http-equiv=["\']?(Content-Security-Policy|X-Frame-Options)["\']?[^>]*>',
        "",
        raw_html,
        flags=re.IGNORECASE,
    )

    def _rewrite_anchor(match: re.Match) -> str:
        prefix, quote, href = match.group(1), match.group(2), match.group(3).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            return match.group(0)
        abs_url = urllib.parse.urljoin(target_url, href)
        proxied = "/browse?url=" + urllib.parse.quote(abs_url, safe="")
        return f"{prefix}{quote}{proxied}{quote}"

    # Route <a href="..."> navigation back through /browse
    cleaned = re.sub(
        r'(<a\b[^>]*?\bhref=)(["\'])([^"\']*)\2',
        _rewrite_anchor,
        cleaned,
        flags=re.IGNORECASE,
    )

    # Resolve relative asset src/href to absolute origin URLs so CSS/JS/images load
    cleaned = re.sub(
        r'\b(src|href)=(["\'])\/\/([^"\']+)\2',
        lambda m: f'{m.group(1)}={m.group(2)}{parsed.scheme}://{m.group(3)}{m.group(2)}',
        cleaned,
        flags=re.IGNORECASE,
    )

    nav_script = (
        f'<base href="{html_lib.escape(target_url, quote=True)}">'
        "<script>"
        "window.onerror=function(){return true;};"
        "try{"
        "var t=document.title||'';"
        f"window.parent.postMessage({{type:'anka-browser-nav',url:{json.dumps(target_url)},title:t}},'*');"
        "}catch(e){}"
        "</script>"
    )

    if re.search(r"<head[^>]*>", cleaned, re.IGNORECASE):
        return re.sub(r"<head[^>]*>", lambda m: m.group(0) + nav_script, cleaned, count=1, flags=re.IGNORECASE)
    return f"<head>{nav_script}</head>{cleaned}"


class AnkaOSHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send_bytes(self, code: int, content_type: str, data: bytes, extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, code: int, obj: dict):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(code, "application/json; charset=utf-8", data)

    def _send_html(self, code: int, content: str):
        self._send_bytes(code, "text/html; charset=utf-8", content.encode("utf-8", errors="replace"))

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8", errors="replace"))
        except Exception:
            return {}

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        path = parsed.path

        # --- Browser endpoints ---
        if path == "/home":
            self._serve_browser_home()
            return
        if path == "/search":
            self._serve_browser_search((qs.get("q") or [""])[0].strip())
            return
        if path in ("/browse", "/proxy"):
            self._serve_browser_proxy((qs.get("url") or [""])[0].strip())
            return

        # --- API GET endpoints ---
        if path == "/api/telemetry":
            self._send_json(200, _macos_telemetry())
            return
        if path == "/api/vfs/list":
            vfs_path = (qs.get("path") or ["C:"])[0]
            self._send_json(200, {"path": backend.normalize_vfs(vfs_path), "items": backend.vfs_list(vfs_path)})
            return
        if path == "/api/vfs/all":
            self._send_json(200, {"files": backend.vfs_all_files()})
            return
        if path == "/api/vfs/read":
            vfs_path = (qs.get("path") or [""])[0]
            host = backend.vfs_to_host(vfs_path)
            exists = host.is_file()
            content = host.read_text(encoding="utf-8", errors="replace") if exists else ""
            self._send_json(200, {"exists": exists, "content": content, "path": backend.normalize_vfs(vfs_path)})
            return

        # --- Static assets ---
        if path.startswith("/assets/"):
            rel = path[len("/assets/"):].lstrip("/")
            target = (ASSETS_DIR / rel).resolve()
            if str(target).startswith(str(ASSETS_DIR.resolve())) and target.is_file():
                ctype, _ = mimetypes.guess_type(str(target))
                self._send_bytes(200, ctype or "application/octet-stream", target.read_bytes())
                return
            self._send_bytes(404, "text/plain", b"Asset not found")
            return

        # --- Static web UI ---
        rel_web = "index.html" if path in ("/", "") else path.lstrip("/")
        target_web = (WEB_DIR / rel_web).resolve()
        if str(target_web).startswith(str(WEB_DIR.resolve())) and target_web.is_file():
            ctype, _ = mimetypes.guess_type(str(target_web))
            self._send_bytes(200, ctype or "text/html; charset=utf-8", target_web.read_bytes())
            return

        self._send_bytes(404, "text/plain", b"Not found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_json_body()

        if path == "/api/turbo":
            if "enabled" in body:
                backend._TURBO_MODE = bool(body["enabled"])
            else:
                backend._TURBO_MODE = not backend._TURBO_MODE
            self._send_json(200, {"turbo": backend._TURBO_MODE})
            return

        if path == "/api/vfs/write":
            host = backend.vfs_to_host(body.get("path", ""))
            host.parent.mkdir(parents=True, exist_ok=True)
            host.write_text(body.get("content", ""), encoding="utf-8")
            self._send_json(200, {"ok": True})
            return

        if path == "/api/vfs/mkdir":
            backend.vfs_to_host(body.get("path", "")).mkdir(parents=True, exist_ok=True)
            self._send_json(200, {"ok": True})
            return

        if path == "/api/vfs/delete":
            host = backend.vfs_to_host(body.get("path", ""))
            if host.is_dir():
                shutil.rmtree(host, ignore_errors=True)
            elif host.is_file():
                host.unlink()
            self._send_json(200, {"ok": True})
            return

        if path == "/api/cli":
            res = backend.run_cli(body.get("cmd", ""), body.get("cwd", "C:/Users/Racer"))
            self._send_json(200, res)
            return

        if path == "/api/run_code":
            out = backend.run_code_snippet(body.get("lang", "python"), body.get("code", ""))
            self._send_json(200, {"output": out})
            return

        self._send_json(404, {"error": "Unknown endpoint"})

    def _serve_browser_home(self):
        page = """<!doctype html><html><head><meta charset="utf-8"><style>
        *{box-sizing:border-box}
        body{margin:0;background:#0d0f15;color:#f4f4f5;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh;padding:24px}
        h1{font-size:48px;margin:0 0 8px;letter-spacing:-1.5px;font-weight:800}
        .g1{color:#ef4444}.g2{color:#f97316}.g3{color:#facc15}.g4{color:#3b82f6}.g5{color:#22c55e}.g6{color:#ef4444}
        p{color:#a1a1aa;font-size:13px;margin:0 0 24px;text-align:center}
        form{display:flex;width:560px;max-width:92vw;gap:8px}
        input{flex:1;padding:12px 16px;border-radius:10px;border:1px solid #3f3f46;background:#161922;color:#fff;font-size:14px;outline:none}
        input:focus{border-color:#ef4444}
        button{padding:12px 22px;border-radius:10px;border:0;background:#ef4444;color:#fff;font-weight:700;cursor:pointer}
        button:hover{background:#dc2626}
        .chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px;justify-content:center}
        .chip{padding:7px 13px;border-radius:999px;background:#161922;border:1px solid #27272a;color:#d4d4d8;font-size:12px;text-decoration:none}
        .chip:hover{border-color:#f97316;color:#fff}
        </style></head><body>
        <h1><span class="g1">A</span><span class="g2">n</span><span class="g3">k</span><span class="g4">a</span><span class="g5">W</span><span class="g6">e</span><span class="g2">b</span></h1>
        <p>AnkaBrowser Gerçek Web Vekili &amp; Arama Motoru — URL yazabilir veya doğrudan arayabilirsiniz</p>
        <form action="/search" method="get"><input name="q" placeholder="Örn: formula 1, wikipedia, python, istanbul..." autofocus><button type="submit">Ara</button></form>
        <div class="chips">
          <a class="chip" href="/browse?url=https%3A%2F%2Fen.wikipedia.org%2Fwiki%2FFormula_One">Wikipedia: Formula 1</a>
          <a class="chip" href="/browse?url=https%3A%2F%2Fnews.ycombinator.com">Hacker News</a>
          <a class="chip" href="/browse?url=https%3A%2F%2Fwww.python.org">Python.org</a>
          <a class="chip" href="/browse?url=https%3A%2F%2Fexample.com">Example.com</a>
        </div>
        <script>
        try{window.parent.postMessage({type:'anka-browser-nav',url:'',title:'AnkaBrowser Ana Sayfa'},'*');}catch(e){}
        </script>
        </body></html>"""
        self._send_html(200, page)

    def _serve_browser_search(self, q: str):
        results = backend.web_search(q) if q else []
        cards = []
        for r in results:
            t = html_lib.escape(r["title"])
            u = html_lib.escape(r["url"])
            s = html_lib.escape(r["snippet"])
            proxy_href = "/browse?url=" + urllib.parse.quote(r["url"], safe="")
            cards.append(
                f'<div class="res"><div class="url">{u}</div>'
                f'<a href="{proxy_href}">{t}</a>'
                f'<div class="snip">{s}</div></div>'
            )
        if not cards:
            cards.append('<div class="res">Sonuç bulunamadı. İnternet bağlantınızı kontrol edin veya doğrudan bir URL girin.</div>')
        page = (
            "<!doctype html><html><head><meta charset='utf-8'><style>"
            "body{margin:0;background:#0d0f15;color:#e4e4e7;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;padding:20px 28px}"
            "form{display:flex;gap:8px;margin-bottom:20px;max-width:680px}"
            "input{flex:1;padding:10px 14px;border-radius:8px;border:1px solid #3f3f46;background:#161922;color:#fff;font-size:14px;outline:none}"
            "button{padding:10px 18px;border-radius:8px;border:0;background:#f97316;color:#090a0e;font-weight:700;cursor:pointer}"
            ".res{margin-bottom:14px;padding:14px;background:#131620;border:1px solid #27272a;border-radius:10px;max-width:740px}"
            ".url{font-size:11px;color:#4ade80;word-break:break-all;margin-bottom:4px}"
            "a{color:#60a5fa;font-size:16px;font-weight:600;text-decoration:none}a:hover{text-decoration:underline}"
            ".snip{font-size:13px;color:#a1a1aa;margin-top:4px;line-height:1.45}"
            "</style></head><body>"
            f"<form action='/search' method='get'><input name='q' value='{html_lib.escape(q)}'><button>Ara</button></form>"
            + "".join(cards)
            + f"<script>try{{window.parent.postMessage({{type:'anka-browser-nav',url:{json.dumps(q)},title:'Arama'}},'*');}}catch(e){{}}</script>"
            + "</body></html>"
        )
        self._send_html(200, page)

    def _serve_browser_proxy(self, target: str):
        if not target:
            self._send_html(400, "<h3>URL eksik</h3>")
            return
        if not target.startswith(("http://", "https://")):
            target = "https://" + target
        try:
            req = urllib.request.Request(
                target,
                headers={
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Encoding": "gzip, deflate",
                    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
                },
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                ctype = resp.headers.get("Content-Type", "text/html; charset=utf-8")
                cenc = resp.headers.get("Content-Encoding", "")
                raw_bytes = _decompress_body(resp.read(), cenc)
                final_url = resp.geturl()

            if "text/html" in ctype or "xhtml" in ctype:
                html_str = raw_bytes.decode("utf-8", errors="replace")
                rewritten = rewrite_html_for_browser(html_str, final_url)
                self._send_html(200, rewritten)
            else:
                self._send_bytes(200, ctype, raw_bytes)
        except Exception as exc:
            err_html = (
                "<body style='background:#0d0f15;color:#f87171;font-family:-apple-system,sans-serif;padding:28px'>"
                "<h3>Sayfa yerleşik pencerede yüklenemedi</h3>"
                f"<p style='color:#d4d4d8'>{html_lib.escape(str(exc))}</p>"
                f"<p><a href='{html_lib.escape(target)}' target='_blank' rel='noopener' "
                "style='display:inline-block;margin-top:8px;padding:10px 16px;background:#ef4444;color:#fff;border-radius:8px;text-decoration:none;font-weight:600'>"
                "Gerçek Tarayıcı Sekmesinde Aç ↗</a></p></body>"
            )
            self._send_html(502, err_html)


class ThreadingHttpServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    parser = argparse.ArgumentParser(description="AnkaOS 4.5 Racer Edition Server")
    parser.add_argument("--port", type=int, default=8765, help="Port to listen on (0 for random)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    backend.init_sandbox()
    try:
        srv = ThreadingHttpServer(("127.0.0.1", args.port), AnkaOSHandler)
    except OSError:
        srv = ThreadingHttpServer(("127.0.0.1", 0), AnkaOSHandler)

    port = srv.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    print(f"AnkaOS 4.5 Racer Edition calisiyor: {url}", flush=True)

    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
