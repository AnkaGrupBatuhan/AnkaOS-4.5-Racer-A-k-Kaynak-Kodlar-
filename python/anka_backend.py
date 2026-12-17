import base64
import ctypes
import html as html_lib
import http.server
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
SANDBOX_ROOT = Path(os.environ.get("ANKA_SANDBOX", "")) if os.environ.get("ANKA_SANDBOX") else (
    Path(os.environ.get("LOCALAPPDATA", str(BASE_DIR))) / "AnkaOS_Racer_Sandbox"
)

_PREV_IDLE = None
_PREV_TOTAL = None
_TURBO_MODE = False
_HTTP_PORT = 0


def b64e(text: str) -> str:
    return base64.b64encode((text or "").encode("utf-8", errors="replace")).decode("ascii")


def b64d(token: str) -> str:
    if not token:
        return ""
    return base64.b64decode(token.encode("ascii")).decode("utf-8", errors="replace")


def normalize_vfs(raw_path: str, cwd: str = "C:/Users/Racer") -> str:
    p = (raw_path or "").strip().replace("\\", "/")
    if not p:
        p = cwd
    if not re.match(r"^[A-Za-z]:", p):
        if p.startswith("/"):
            p = (cwd[:2] if len(cwd) >= 2 else "C:") + p
        else:
            p = cwd.rstrip("/") + "/" + p
    drive = p[:2].upper()
    rest = p[2:]
    parts = []
    for seg in rest.split("/"):
        if not seg or seg == ".":
            continue
        if seg == "..":
            if parts:
                parts.pop()
        else:
            parts.append(seg)
    return drive if not parts else f"{drive}/{'/'.join(parts)}"


def vfs_to_host(vfs_path: str) -> Path:
    norm = normalize_vfs(vfs_path)
    drive = norm[0].upper()
    drive_dir = SANDBOX_ROOT / f"{drive}_Drive"
    rel = norm[2:].lstrip("/")
    target = (drive_dir / rel).resolve()
    if not str(target).startswith(str(drive_dir.resolve())):
        return drive_dir
    return target


def init_sandbox() -> None:
    seed_dirs = [
        "C:/Users/Racer/Desktop",
        "C:/Users/Racer/Documents",
        "C:/Users/Racer/Pictures",
        "C:/AnkaOS/System",
        "D:/Games/AnkaRacer3D",
        "D:/Projects/AnkaOS_Native",
        "D:/Projects/WebLab",
    ]
    for d in seed_dirs:
        vfs_to_host(d).mkdir(parents=True, exist_ok=True)

    seeds = {
        "C:/Users/Racer/Documents/hosgeldiniz.txt": (
            "AnkaOS 4.5 Racer Edition (Saf C# WPF + Python)\n\n"
            "1. AnkaBrowser: URL yazmadan Google arama kelimesi yazin, iframe engeli olmadan gezinin.\n"
            "2. AnkaCode Studio: HTML, CSS, JS, TypeScript, Python, C#, JSON, Markdown yazip calistirin.\n"
            "3. AnkaTerm CLI: 'help', 'dir', 'sysinfo', 'turbo-mode on', 'race-start' komutlarini kullanin.\n"
            "4. AnkaRacer 3D: Gece otoyolunda Nitro destekli 3D yaris deneyimi!\n"
        ),
        "C:/Users/Racer/Documents/telemetry_notes.md": (
            "# AnkaOS 4.5 Telemetry Benchmarks\n\n"
            "- Idle CPU Load: **12% - 18%**\n"
            "- Turbo Mode Boost: **+35% Frame Pacing (144 Hz)**\n"
            "- Active Daemons: `AnkaOS_Racer.exe`, `anka_backend.py`\n"
        ),
        "C:/AnkaOS/System/kernel.cfg": (
            "# AnkaOS 4.5 Racer Edition Kernel Config\n"
            "EDITION=RACER_4.5_PRO\n"
            "SHELL=AnkaOS_Racer.WPF\n"
            "PYTHON_DAEMON=anka_backend.py\n"
            "TURBO_MODE=false\n"
        ),
        "D:/Games/AnkaRacer3D/highscores.json": json.dumps(
            [
                {"driver": "ANKA_PRO", "score": 4850, "topSpeed": 312, "date": "2026-11-16"},
                {"driver": "APEX_TURBO", "score": 3420, "topSpeed": 289, "date": "2026-11-15"},
                {"driver": "NIGHT_SHIFT", "score": 2150, "topSpeed": 264, "date": "2026-11-14"},
            ],
            indent=2,
        ),
        "D:/Projects/WebLab/racer_widget.html": (
            "<!doctype html>\n<html lang=\"tr\">\n<head>\n  <meta charset=\"utf-8\" />\n"
            "  <style>\n    body { margin:0; font-family:Segoe UI,sans-serif; background:#0b0c10; color:#f4f4f5; display:flex; align-items:center; justify-content:center; height:100vh; }\n"
            "    .card { border:1px solid #ef4444; background:#14161f; padding:24px 32px; border-radius:10px; text-align:center; }\n"
            "    h1 { margin:0 0 8px; color:#ef4444; font-size:22px; }\n"
            "    button { margin-top:12px; padding:8px 18px; border:0; border-radius:6px; background:#f97316; color:#090a0e; font-weight:700; cursor:pointer; }\n"
            "  </style>\n</head>\n<body>\n  <div class=\"card\">\n    <h1>AnkaCode HTML + CSS + JS</h1>\n"
            "    <p id=\"rpm\">RPM: 3200</p>\n    <button onclick=\"boost()\">NOS Boost</button>\n  </div>\n"
            "  <script>\n    var rpm = 3200;\n    function boost() { rpm = Math.min(9000, rpm + 1200); document.getElementById('rpm').innerText = 'RPM: ' + rpm; }\n"
            "  </script>\n</body>\n</html>\n"
        ),
        "D:/Projects/WebLab/style.css": (
            "body {\n  background: #090a0e;\n  color: #f4f4f5;\n  font-family: 'Segoe UI', sans-serif;\n}\n"
            ".racer-card {\n  border: 2px solid #ef4444;\n  background: #141722;\n  padding: 20px;\n  border-radius: 8px;\n}\n"
            ".btn-turbo {\n  background: #f97316;\n  color: #090a0e;\n  font-weight: bold;\n  padding: 10px 18px;\n  border: none;\n}\n"
        ),
        "D:/Projects/WebLab/telemetry_demo.js": (
            "// AnkaCode JavaScript Ornegi\n"
            "var speed = 140;\n"
            "var nos = 100;\n"
            "for (var i = 1; i <= 5; i++) {\n"
            "  speed += 32;\n"
            "  nos -= 12;\n"
            "  console.log('Tur ' + i + ' -> Hiz: ' + speed + ' km/h | NOS: %' + nos);\n"
            "}\n"
        ),
        "D:/Projects/WebLab/racer_types.ts": (
            "// AnkaCode TypeScript Ornegi\n"
            "interface TelemetryPacket {\n  driver: string;\n  speedKmh: number;\n  rpm: number;\n}\n"
            "function formatTelemetry(p: TelemetryPacket): string {\n"
            "  return p.driver + ' @ ' + p.speedKmh + ' km/h (' + p.rpm + ' RPM)';\n"
            "}\n"
            "console.log(formatTelemetry({ driver: 'ANKA_GT', speedKmh: 318, rpm: 8400 }));\n"
        ),
        "D:/Projects/AnkaOS_Native/hello_racer.py": (
            "import platform\n"
            "print('AnkaOS Python Motoru Hazir:', platform.system(), platform.release())\n"
            "for gear in range(1, 7):\n"
            "    print(f'Vites {gear} -> {gear * 54} km/h')\n"
        ),
        "D:/Projects/AnkaOS_Native/RacerInfo.cs": (
            "using System;\n"
            "class RacerInfo {\n"
            "    static void Main() {\n"
            "        Console.WriteLine(\"AnkaOS 4.5 C# Native Calisiyor!\");\n"
            "    }\n"
            "}\n"
        ),
        "D:/Projects/AnkaOS_Native/WindowManager.cs": (
            "using System;\nusing System.Windows;\nusing System.Windows.Controls;\n"
            "namespace AnkaOS.Racer {\n  public class WindowHelper {\n"
            "    public static void Focus(UIElement el, int z) { Panel.SetZIndex(el, z); }\n  }\n}\n"
        ),
        "D:/Projects/AnkaOS_Native/anka_bridge.py": (
            "import json, time\n"
            "print(json.dumps({'status': 'ok', 'engine': 'AnkaPython 3', 'ts': int(time.time())}, indent=2))\n"
        ),
    }

    for vpath, content in seeds.items():
        host = vfs_to_host(vpath)
        if not host.exists():
            host.write_text(content, encoding="utf-8")

    # Copy bundled asset images to Pictures if present
    if ASSETS_DIR.is_dir():
        pics = vfs_to_host("C:/Users/Racer/Pictures")
        for jpg in ASSETS_DIR.glob("*.jpg"):
            dst = pics / jpg.name
            if not dst.exists():
                try:
                    shutil.copy2(jpg, dst)
                except Exception:
                    pass


def get_system_telemetry() -> dict:
    global _PREV_IDLE, _PREV_TOTAL
    cpu_pct = 14.0
    ram_pct = 32.0
    ram_used_mb = 2048
    ram_total_mb = 8192

    if os.name == "nt":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            mem = MEMORYSTATUSEX()
            mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                ram_pct = max(1.0, min(99.0, float(mem.dwMemoryLoad)))
                ram_total_mb = max(1, int(mem.ullTotalPhys // (1024 * 1024)))
                avail_mb = int(mem.ullAvailPhys // (1024 * 1024))
                ram_used_mb = max(1, ram_total_mb - avail_mb)

            class FILETIME(ctypes.Structure):
                _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

            idle_ft, kernel_ft, user_ft = FILETIME(), FILETIME(), FILETIME()
            if ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle_ft), ctypes.byref(kernel_ft), ctypes.byref(user_ft)
            ):
                idle = (int(idle_ft.dwHighDateTime) << 32) | int(idle_ft.dwLowDateTime)
                kernel = (int(kernel_ft.dwHighDateTime) << 32) | int(kernel_ft.dwLowDateTime)
                user = (int(user_ft.dwHighDateTime) << 32) | int(user_ft.dwLowDateTime)
                total = kernel + user
                if _PREV_IDLE is not None and _PREV_TOTAL is not None and total > _PREV_TOTAL and idle >= _PREV_IDLE:
                    d_idle = idle - _PREV_IDLE
                    d_total = total - _PREV_TOTAL
                    busy = max(0, d_total - d_idle)
                    cpu_pct = max(2.0, min(99.0, (busy / float(d_total)) * 100.0))
                _PREV_IDLE = idle
                _PREV_TOTAL = total
        except Exception:
            pass
    else:
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                parts = [int(x) for x in f.readline().split()[1:8]]
            idle = parts[3] + parts[4]
            total = sum(parts)
            if _PREV_IDLE is not None and _PREV_TOTAL is not None and total > _PREV_TOTAL:
                cpu_pct = max(2.0, min(99.0, (1.0 - (idle - _PREV_IDLE) / float(total - _PREV_TOTAL)) * 100.0))
            _PREV_IDLE = idle
            _PREV_TOTAL = total
        except Exception:
            pass

    return {
        "cpu": round(max(1.0, min(99.0, cpu_pct)), 1),
        "ramPct": round(max(1.0, min(99.0, ram_pct)), 1),
        "ramUsedMb": ram_used_mb,
        "ramTotalMb": ram_total_mb,
        "turbo": _TURBO_MODE,
        "httpPort": _HTTP_PORT,
    }


def vfs_list(vfs_path: str) -> list:
    norm = normalize_vfs(vfs_path)
    host = vfs_to_host(norm)
    items = []
    if not host.exists():
        return items
    for entry in sorted(host.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        child_vfs = f"{norm}/{entry.name}"
        size = 0 if entry.is_dir() else entry.stat().st_size
        items.append({
            "name": entry.name,
            "path": child_vfs,
            "type": "folder" if entry.is_dir() else "file",
            "size": size,
            "hostPath": str(entry),
        })
    return items


def vfs_all_files() -> list:
    files = []
    for drive in ("C", "D"):
        root = SANDBOX_ROOT / f"{drive}_Drive"
        if not root.exists():
            continue
        for p in sorted(root.rglob("*")):
            if p.is_file():
                rel = p.relative_to(root).as_posix()
                files.append({
                    "name": p.name,
                    "path": f"{drive}:/{rel}",
                    "size": p.stat().st_size,
                    "hostPath": str(p),
                })
    return files


def web_search(query: str) -> list:
    q = (query or "").strip()
    if not q:
        return []
    results = []
    try:
        req = urllib.request.Request(
            f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(q)}",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0"},
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        pattern = re.compile(
            r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
            re.DOTALL,
        )
        for m in pattern.finditer(raw):
            href = html_lib.unescape(m.group(1))
            if "uddg=" in href:
                parsed = urllib.parse.urlparse(href if href.startswith("http") else "https:" + href)
                qs = urllib.parse.parse_qs(parsed.query)
                if "uddg" in qs:
                    href = qs["uddg"][0]
            if not href.startswith("http") or "duckduckgo.com/y.js" in href:
                continue
            title = html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
            snippet = html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(3))).strip()
            if title:
                results.append({"title": title, "url": href, "snippet": snippet})
            if len(results) >= 10:
                break
    except Exception:
        pass

    if not results:
        try:
            api_url = (
                "https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch="
                + urllib.parse.quote(q)
                + "&format=json&utf8=1&srlimit=6"
            )
            with urllib.request.urlopen(api_url, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            for item in data.get("query", {}).get("search", []):
                slug = urllib.parse.quote(item["title"].replace(" ", "_"))
                results.append({
                    "title": f"{item['title']} - Wikipedia",
                    "url": f"https://en.wikipedia.org/wiki/{slug}",
                    "snippet": html_lib.unescape(re.sub(r"<[^>]+>", "", item.get("snippet", ""))),
                })
        except Exception:
            pass
    return results


def rewrite_html_for_embedded(raw_html: str, target_url: str) -> str:
    parsed = urllib.parse.urlparse(target_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    cleaned = re.sub(
        r'<meta[^>]+http-equiv=["\']?(Content-Security-Policy|X-Frame-Options)["\']?[^>]*>',
        "",
        raw_html,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r'\b(href|src)=["\']\/([^/"\'][^"\']*)["\']',
        lambda m: f'{m.group(1)}="{origin}/{m.group(2)}"',
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r'\b(href|src)=["\']\/\/([^"\']+)["\']',
        lambda m: f'{m.group(1)}="{parsed.scheme}://{m.group(2)}"',
        cleaned,
        flags=re.IGNORECASE,
    )
    inject = (
        f'<base href="{origin}/">'
        '<script>window.onerror=function(){return true;};</script>'
    )
    if re.search(r"<head[^>]*>", cleaned, re.IGNORECASE):
        return re.sub(r"<head[^>]*>", lambda m: m.group(0) + inject, cleaned, count=1, flags=re.IGNORECASE)
    return f"<head>{inject}</head>{cleaned}"


class AnkaBrowserHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/home":
            page = """<!doctype html><html><head><meta charset="utf-8"><style>
            body{margin:0;background:#0d0f15;color:#f4f4f5;font-family:'Segoe UI',sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center;height:100vh}
            h1{font-size:44px;margin:0 0 8px;letter-spacing:-1px}
            .g1{color:#ef4444}.g2{color:#f97316}.g3{color:#facc15}.g4{color:#3b82f6}.g5{color:#22c55e}.g6{color:#ef4444}
            p{color:#a1a1aa;font-size:13px;margin:0 0 22px}
            form{display:flex;width:540px;max-width:90vw;gap:8px}
            input{flex:1;padding:12px 16px;border-radius:8px;border:1px solid #3f3f46;background:#161922;color:#fff;font-size:14px;outline:none}
            button{padding:12px 22px;border-radius:8px;border:0;background:#ef4444;color:#fff;font-weight:700;cursor:pointer}
            </style></head><body>
            <h1><span class="g1">G</span><span class="g2">o</span><span class="g3">o</span><span class="g4">g</span><span class="g5">l</span><span class="g6">e</span></h1>
            <p>AnkaBrowser Engelsiz Arama Motoru (URL yazmadan normal metinle arayin)</p>
            <form action="/search" method="get"><input name="q" placeholder="Orn: formula 1, istanbul hava durumu, python..." autofocus><button type="submit">Ara</button></form>
            </body></html>"""
            self._send_html(200, page)
            return

        if parsed.path == "/search":
            q = (qs.get("q") or [""])[0].strip()
            results = web_search(q)
            cards = []
            for r in results:
                t = html_lib.escape(r["title"])
                u = html_lib.escape(r["url"])
                s = html_lib.escape(r["snippet"])
                proxy_href = "/proxy?url=" + urllib.parse.quote(r["url"], safe="")
                cards.append(
                    f'<div class="res"><div class="url">{u}</div>'
                    f'<a href="{proxy_href}">{t}</a>'
                    f'<div class="snip">{s}</div></div>'
                )
            if not cards:
                cards.append('<div class="res">Sonuc bulunamadi. Internet baglantinizi kontrol edin.</div>')
            page = (
                "<!doctype html><html><head><meta charset='utf-8'><style>"
                "body{margin:0;background:#0d0f15;color:#e4e4e7;font-family:'Segoe UI',sans-serif;padding:20px 32px}"
                "form{display:flex;gap:8px;margin-bottom:20px;max-width:680px}"
                "input{flex:1;padding:10px 14px;border-radius:6px;border:1px solid #3f3f46;background:#161922;color:#fff;font-size:14px}"
                "button{padding:10px 18px;border-radius:6px;border:0;background:#f97316;color:#090a0e;font-weight:700;cursor:pointer}"
                ".res{margin-bottom:18px;padding:14px;background:#131620;border:1px solid #27272a;border-radius:8px;max-width:740px}"
                ".url{font-size:11px;color:#4ade80;word-break:break-all;margin-bottom:4px}"
                "a{color:#60a5fa;font-size:16px;font-weight:600;text-decoration:none}a:hover{text-decoration:underline}"
                ".snip{font-size:13px;color:#a1a1aa;margin-top:4px;line-height:1.45}"
                "</style></head><body>"
                f"<form action='/search' method='get'><input name='q' value='{html_lib.escape(q)}'><button>Google Ara</button></form>"
                + "".join(cards)
                + "</body></html>"
            )
            self._send_html(200, page)
            return

        if parsed.path == "/proxy":
            target = (qs.get("url") or [""])[0].strip()
            if not target:
                self._send_html(400, "<h3>URL eksik</h3>")
                return
            if not target.startswith("http"):
                target = "https://" + target
            try:
                req = urllib.request.Request(
                    target,
                    headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0",
                        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                    },
                )
                with urllib.request.urlopen(req, timeout=9) as resp:
                    ctype = resp.headers.get("Content-Type", "text/html; charset=utf-8")
                    raw_bytes = resp.read()
                    final_url = resp.geturl()
                if "text/html" in ctype or "xhtml" in ctype:
                    html_str = raw_bytes.decode("utf-8", errors="replace")
                    rewritten = rewrite_html_for_embedded(html_str, final_url)
                    self._send_html(200, rewritten)
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.end_headers()
                    self.wfile.write(raw_bytes)
            except Exception as exc:
                self._send_html(502, f"<body style='background:#0d0f15;color:#f87171;font-family:Segoe UI;padding:24px'><h3>Sayfa yuklenemedi</h3><p>{html_lib.escape(str(exc))}</p></body>")
            return

        self._send_html(404, "Not found")

    def _send_html(self, code: int, content: str):
        data = content.encode("utf-8", errors="replace")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class ThreadingHttpServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def start_local_http():
    global _HTTP_PORT
    srv = ThreadingHttpServer(("127.0.0.1", 0), AnkaBrowserHandler)
    _HTTP_PORT = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()


def run_cli(cmd_line: str, cwd: str) -> dict:
    global _TURBO_MODE
    raw = (cmd_line or "").strip()
    if not raw:
        return {"output": "", "cwd": cwd, "action": ""}

    if ">" in raw and raw.lower().startswith("echo "):
        left, right = raw.split(">", 1)
        text = left[5:].strip().strip('"').strip("'")
        target = normalize_vfs(right.strip(), cwd)
        host = vfs_to_host(target)
        host.parent.mkdir(parents=True, exist_ok=True)
        host.write_text(text + "\n", encoding="utf-8")
        return {"output": f"Yazildi -> {target}", "cwd": cwd, "action": ""}

    parts = raw.split()
    cmd = parts[0].lower()
    args = parts[1:]

    if cmd == "help":
        return {
            "output": (
                "AnkaTerm Python Komutlari:\n"
                "  help                Bu yardim listesini gosterir\n"
                "  dir / ls            Bulunulan klasoru listeler\n"
                "  cd <yol>            Klasor degistirir (orn: cd D:/Projects)\n"
                "  mkdir <ad>          Yeni klasor olusturur\n"
                "  cat / type <dosya>  Dosya icerigini okur\n"
                "  echo <yazi> > f.txt Dosyaya yazar\n"
                "  cls / clear         Terminali temizler\n"
                "  sysinfo             Gercek CPU/RAM/Sandbox bilgisini gosterir\n"
                "  tasklist            Calisan sistem sureclerini listeler\n"
                "  taskkill <pid>      Pencere surecini sonlandirir\n"
                "  turbo-mode [on|off] Turbo Performans Modunu acar/kapatir\n"
                "  race-start          AnkaRacer 3D oyununu baslatir\n"
                "  python <kod>        Python kodunu dogrudan calistirir"
            ),
            "cwd": cwd,
            "action": "",
        }
    if cmd in ("cls", "clear"):
        return {"output": "", "cwd": cwd, "action": "clear"}
    if cmd in ("dir", "ls"):
        target = normalize_vfs(" ".join(args), cwd) if args else cwd
        entries = vfs_list(target)
        lines = [f" Dizin: {target}"]
        for item in entries:
            tag = "<DIR>" if item["type"] == "folder" else f"{item['size']:>7} B"
            lines.append(f"  {tag}  {item['name']}")
        if not entries:
            lines.append("  (Bos klasor)")
        return {"output": "\n".join(lines), "cwd": cwd, "action": ""}
    if cmd == "cd":
        if not args:
            return {"output": cwd, "cwd": cwd, "action": ""}
        target = normalize_vfs(" ".join(args), cwd)
        host = vfs_to_host(target)
        if host.exists() and host.is_dir():
            return {"output": "", "cwd": target, "action": ""}
        return {"output": f"Klasor bulunamadi: {target}", "cwd": cwd, "action": ""}
    if cmd == "mkdir":
        if not args:
            return {"output": "Kullanim: mkdir <klasor_adi>", "cwd": cwd, "action": ""}
        target = normalize_vfs(" ".join(args), cwd)
        vfs_to_host(target).mkdir(parents=True, exist_ok=True)
        return {"output": f"Olusturuldu: {target}", "cwd": cwd, "action": ""}
    if cmd in ("cat", "type"):
        if not args:
            return {"output": "Kullanim: cat <dosya>", "cwd": cwd, "action": ""}
        target = normalize_vfs(" ".join(args), cwd)
        host = vfs_to_host(target)
        if host.exists() and host.is_file():
            return {"output": host.read_text(encoding="utf-8", errors="replace"), "cwd": cwd, "action": ""}
        return {"output": f"Dosya bulunamadi: {target}", "cwd": cwd, "action": ""}
    if cmd == "sysinfo":
        t = get_system_telemetry()
        return {
            "output": (
                f"AnkaOS 4.5 Racer Edition (Saf C# WPF + Python {sys.version.split()[0]})\n"
                f"CPU Yuku : %{t['cpu']}\n"
                f"RAM      : {t['ramUsedMb']} MB / {t['ramTotalMb']} MB (%{t['ramPct']})\n"
                f"Turbo    : {'AKTIF' if _TURBO_MODE else 'KAPALI'}\n"
                f"Sandbox  : {SANDBOX_ROOT}"
            ),
            "cwd": cwd,
            "action": "",
        }
    if cmd == "tasklist":
        return {"output": "__TASKLIST__", "cwd": cwd, "action": "tasklist"}
    if cmd == "taskkill" and args:
        return {"output": f"Sonlandirma istegi gonderildi: PID {args[0]}", "cwd": cwd, "action": f"taskkill:{args[0]}"}
    if cmd == "turbo-mode":
        if args and args[0].lower() in ("on", "ac", "1", "true"):
            _TURBO_MODE = True
        elif args and args[0].lower() in ("off", "kapat", "0", "false"):
            _TURBO_MODE = False
        else:
            _TURBO_MODE = not _TURBO_MODE
        return {
            "output": f"Turbo Performans Modu: {'AKTIF' if _TURBO_MODE else 'KAPALI'}",
            "cwd": cwd,
            "action": f"turbo:{'on' if _TURBO_MODE else 'off'}",
        }
    if cmd == "race-start":
        return {"output": "AnkaRacer 3D baslatiliyor...", "cwd": cwd, "action": "race-start"}
    if cmd == "python":
        code = raw[6:].strip()
        if not code:
            return {"output": f"Python {sys.version.split()[0]} hazir. Ornek: python print(2**10)", "cwd": cwd, "action": ""}
        try:
            proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=5)
            out = (proc.stdout or "") + (proc.stderr or "")
            return {"output": out.strip() or "(Tamamlandi)", "cwd": cwd, "action": ""}
        except Exception as exc:
            return {"output": f"Python hatasi: {exc}", "cwd": cwd, "action": ""}

    return {"output": f"Bilinmeyen komut: '{cmd}'. Komutlar icin 'help' yazin.", "cwd": cwd, "action": ""}


def run_code_snippet(lang: str, code: str) -> str:
    lang = (lang or "").lower()
    if lang == "python":
        try:
            proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=8)
            return ((proc.stdout or "") + (proc.stderr or "")).strip() or "(Cikti yok, cikis kodu: 0)"
        except Exception as exc:
            return f"Calistirma hatasi: {exc}"

    if lang == "csharp":
        windir = os.environ.get("WINDIR", r"C:\Windows")
        csc = Path(windir) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
        if not csc.exists():
            return "csc.exe bulunamadi."
        tmp_dir = SANDBOX_ROOT / "_temp_compile"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        cs_file = tmp_dir / "UserSnippet.cs"
        exe_file = tmp_dir / "UserSnippet.exe"
        cs_file.write_text(code, encoding="utf-8")
        try:
            comp = subprocess.run(
                [str(csc), "/nologo", f"/out:{exe_file}", str(cs_file)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if comp.returncode != 0:
                return f"Derleme Hatasi:\n{comp.stdout}\n{comp.stderr}".strip()
            runp = subprocess.run([str(exe_file)], capture_output=True, text=True, timeout=5)
            return ((runp.stdout or "") + (runp.stderr or "")).strip() or "(C# programi basariyla calisti)"
        except Exception as exc:
            return f"C# calistirma hatasi: {exc}"

    if lang in ("javascript", "js"):
        if os.name == "nt":
            tmp_dir = SANDBOX_ROOT / "_temp_compile"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            js_file = tmp_dir / "run_tmp.js"
            shim = "var console={log:function(){var a=[];for(var i=0;i<arguments.length;i++)a.push(''+arguments[i]);WScript.Echo(a.join(' '));}};\n"
            js_file.write_text(shim + code, encoding="utf-8")
            try:
                proc = subprocess.run(["cscript", "//Nologo", "//E:JScript", str(js_file)], capture_output=True, text=True, timeout=5)
                return ((proc.stdout or "") + (proc.stderr or "")).strip() or "(JS calisti)"
            except Exception as exc:
                return f"JS hatasi: {exc}"
        return "(JS tarayici/onizleme panelinde calistirildi)"

    if lang in ("typescript", "ts"):
        stripped = re.sub(r"\binterface\s+\w+\s*\{[^}]*\}", "", code)
        stripped = re.sub(r":\s*(string|number|boolean|any|void|TelemetryPacket)\b", "", stripped)
        return "[TypeScript -> JS]\n" + run_code_snippet("js", stripped)

    if lang == "json":
        try:
            parsed = json.loads(code)
            return "Gecerli JSON!\n" + json.dumps(parsed, indent=2, ensure_ascii=False)
        except Exception as exc:
            return f"JSON Hatasi: {exc}"

    if lang == "html":
        return "[HTML] Canli Onizleme panelinde acildi."
    if lang == "css":
        return "[CSS] Ornek Racer bileseni uzerinde Canli Onizleme panelinde uygulandi."
    if lang in ("markdown", "md"):
        return "[Markdown] Onizleme panelinde gosterildi."

    return f"[{lang}] Dosya diske kaydedildi."


def handle_request(req_id: str, op: str, payload_json: str) -> str:
    payload = json.loads(payload_json) if payload_json else {}
    res = {}
    if op == "telemetry":
        res = get_system_telemetry()
    elif op == "vfs_list":
        res = {"items": vfs_list(payload.get("path", "C:"))}
    elif op == "vfs_all":
        res = {"files": vfs_all_files()}
    elif op == "vfs_read":
        host = vfs_to_host(payload.get("path", ""))
        res = {"exists": host.is_file(), "content": host.read_text(encoding="utf-8", errors="replace") if host.is_file() else ""}
    elif op == "vfs_write":
        host = vfs_to_host(payload.get("path", ""))
        host.parent.mkdir(parents=True, exist_ok=True)
        host.write_text(payload.get("content", ""), encoding="utf-8")
        res = {"ok": True}
    elif op == "vfs_mkdir":
        vfs_to_host(payload.get("path", "")).mkdir(parents=True, exist_ok=True)
        res = {"ok": True}
    elif op == "vfs_delete":
        host = vfs_to_host(payload.get("path", ""))
        if host.is_dir():
            shutil.rmtree(host, ignore_errors=True)
        elif host.is_file():
            host.unlink()
        res = {"ok": True}
    elif op == "cli":
        res = run_cli(payload.get("cmd", ""), payload.get("cwd", "C:/Users/Racer"))
    elif op == "search":
        res = {"results": web_search(payload.get("q", ""))}
    elif op == "run_code":
        res = {"output": run_code_snippet(payload.get("lang", "python"), payload.get("code", ""))}
    else:
        res = {"error": f"Unknown op: {op}"}
    return f"{req_id}\t{b64e(json.dumps(res, ensure_ascii=False))}\n"


if __name__ == "__main__":
    init_sandbox()
    start_local_http()
    sys.stdout.write("READY\n")
    sys.stdout.flush()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        if line == "QUIT":
            break
        parts = line.split("\t", 2)
        if len(parts) < 2:
            continue
        req_id = parts[0]
        op = parts[1]
        payload_json = b64d(parts[2]) if len(parts) > 2 else "{}"
        try:
            out_line = handle_request(req_id, op, payload_json)
        except Exception as exc:
            out_line = f"{req_id}\t{b64e(json.dumps({'error': str(exc)}))}\n"
        sys.stdout.write(out_line)
        sys.stdout.flush()
