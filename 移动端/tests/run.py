# -*- coding: utf-8 -*-
"""移动版测试跑批：起一个本地静态服务器，用无头 Chrome 跑自测/冒烟页面，顺便截图。

用法：
    python tests\\run.py            # 自测 + 冒烟
    python tests\\run.py --shots    # 额外拍几张手机尺寸截图
"""
import argparse
import http.server
import os
import re
import socketserver
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(ROOT) if os.path.basename(ROOT) == "tests" else ROOT

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def find_chrome():
    for path in CHROME_CANDIDATES:
        if os.path.exists(path):
            return path
    raise SystemExit("找不到 Chrome / Edge，无法跑无头测试")


def serve(directory):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=directory, **kwargs)

        def log_message(self, *args):
            pass

    httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def strip_tags(html):
    text = re.sub(r"<br\s*/?>", "\n", html)
    text = re.sub(r"<[^>]+>", "", text)
    return (text.replace("&lt;", "<").replace("&gt;", ">")
                .replace("&amp;", "&").replace("&quot;", '"'))


def run_page(chrome, url, timeout_ms=25000):
    with tempfile.TemporaryDirectory(prefix="fxkw-") as profile:
        cmd = [
            chrome, "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions",
            f"--user-data-dir={profile}",
            f"--virtual-time-budget={timeout_ms}",
            "--dump-dom", url,
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=180,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    html = proc.stdout.decode("utf-8", "replace")
    m = re.search(r'<pre id="out">(.*?)</pre>', html, re.S)
    body = strip_tags(m.group(1)) if m else ""
    return html, body


def shot(chrome, url, path, width=390, height=844, scale=2):
    with tempfile.TemporaryDirectory(prefix="fxkw-") as profile:
        cmd = [
            chrome, "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--hide-scrollbars",
            f"--user-data-dir={profile}",
            f"--window-size={width},{height}",
            f"--force-device-scale-factor={scale}",
            "--virtual-time-budget=4000",
            f"--screenshot={path}", url,
        ]
        subprocess.run(cmd, capture_output=True, timeout=120,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def report(title, body):
    print("=" * 60)
    print(title)
    print("=" * 60)
    lines = [ln for ln in body.splitlines() if ln.strip()]
    for ln in lines:
        print(ln)
    summary = ""
    for ln in reversed(lines):
        if re.search(r"\d+/\d+ passed", ln):
            summary = ln
            break
    ok = bool(summary) and summary.split("/")[0].strip().endswith(str(int(summary.split("/")[0].strip().split()[-1])))
    nums = re.search(r"(\d+)/(\d+) passed", summary) if summary else None
    passed = nums and nums.group(1) == nums.group(2)
    return passed, summary or "没有拿到结果"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--shots", action="store_true", help="额外截图")
    args = parser.parse_args()

    chrome = find_chrome()
    httpd, port = serve(ROOT)
    base = f"http://127.0.0.1:{port}"
    results = []
    try:
        _, body = run_page(chrome, f"{base}/tests/selftest.html")
        ok, summary = report("引擎自测 tests/selftest.html", body)
        results.append(("自测", ok, summary))

        _, body = run_page(chrome, f"{base}/tests/smoke.html", timeout_ms=40000)
        ok, summary = report("界面冒烟 tests/smoke.html", body)
        results.append(("冒烟", ok, summary))

        if args.shots:
            shots_dir = os.path.join(ROOT, "shots")
            os.makedirs(shots_dir, exist_ok=True)
            shot(chrome, f"{base}/index.html", os.path.join(shots_dir, "market.png"))
            print("截图已保存到 shots/")
    finally:
        httpd.shutdown()

    print("=" * 60)
    all_ok = True
    for name, ok, summary in results:
        print(f"{'通过' if ok else '失败'}  {name}  {summary}")
        all_ok = all_ok and ok
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
