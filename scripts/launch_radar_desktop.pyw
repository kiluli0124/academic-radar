#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
双雷达学术工作台 · 桌面一键双模启动器（方案 1 本地实时服务 + 方案 3 云端直达融合版）
- 使用 pythonw.exe 运行，全程零黑框闪烁
- 默认模式 (auto)：
  1) 检测本地 127.0.0.1:8765 是否已就绪；若未运行则在后台静默拉起本地静态服务（读取最新本地 data/*.json，不受 git push 是否成功限制）
  2) 若本机端口或本地服务异常，自动无缝回退至 GitHub Pages 云端版 (https://kiluli0124.github.io/academic-radar/)
  3) 自动调用 Edge / Chrome 的 --app 独立桌面软件窗口模式打开（无浏览器地址栏干扰）
- 亦支持命令行参数：--cloud（直接打开云端版）或 --server（内部后台静态服务守护进程，闲置 6 小时自动退出释放内存）
"""
from __future__ import annotations

import http.client
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

ROOT_DIR = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
PORT = 8765
LOCAL_URL = f"http://{HOST}:{PORT}/"
CLOUD_URL = "https://kiluli0124.github.io/academic-radar/?from=local"
IDLE_TIMEOUT_SECONDS = 6 * 3600  # 闲置 6 小时自动释放后台轻量进程


class NoCacheDataHandler(SimpleHTTPRequestHandler):
    """对 /data/*.json 禁用强缓存，确保每次打开都实时读取最新同步结果；屏蔽控制台日志避免 pythonw 无标准流报错。"""

    last_active = time.time()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT_DIR), **kwargs)

    def end_headers(self) -> None:
        NoCacheDataHandler.last_active = time.time()
        if self.path.startswith("/data/") or self.path.endswith(".json") or self.path in ("/", "/index.html"):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        super().end_headers()

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass


def run_background_server() -> None:
    os.chdir(str(ROOT_DIR))
    httpd = ThreadingHTTPServer((HOST, PORT), NoCacheDataHandler)
    httpd.daemon_threads = True

    def watchdog() -> None:
        while True:
            time.sleep(300)
            if time.time() - NoCacheDataHandler.last_active > IDLE_TIMEOUT_SECONDS:
                httpd.shutdown()
                return

    threading.Thread(target=watchdog, daemon=True).start()
    httpd.serve_forever()


def is_local_server_ready(timeout: float = 0.5) -> bool:
    """直连本机回环网卡校验 HTTP 服务，彻底绕过系统全局 HTTP_PROXY 代理干扰。"""
    conn = None
    try:
        conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
        conn.request("HEAD", "/index.html")
        resp = conn.getresponse()
        return resp.status == 200
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def ensure_local_server() -> bool:
    if is_local_server_ready():
        return True

    if not (ROOT_DIR / "index.html").exists():
        return False

    # 定位 pythonw.exe 以确保后台子进程无任何控制台黑框
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    runner = str(pythonw if pythonw.exists() else exe)

    creationflags = 0
    if os.name == "nt":
        creationflags = (
            getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        )

    try:
        subprocess.Popen(
            [runner, str(Path(__file__).resolve()), "--server"],
            cwd=str(ROOT_DIR),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
            close_fds=True,
        )
    except Exception:
        return False

    deadline = time.time() + 3.0
    while time.time() < deadline:
        if is_local_server_ready(timeout=0.25):
            return True
        time.sleep(0.12)
    return False


def open_in_app_window(url: str) -> None:
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe")),
    ]
    for browser in candidates:
        if browser.exists():
            try:
                subprocess.Popen(
                    [str(browser), f"--app={url}"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                )
                return
            except Exception:
                continue

    # 兜底：调用系统默认浏览器打开
    os.startfile(url)  # type: ignore[attr-defined]


def main() -> None:
    args = set(sys.argv[1:])
    if "--server" in args:
        run_background_server()
        return

    if "--cloud" in args:
        open_in_app_window(CLOUD_URL)
        return

    # 默认融合模式：优先本地实时工作台（无视 GitHub 网络状态），异常时自动无缝回退云端 GitHub Pages
    if ensure_local_server():
        open_in_app_window(LOCAL_URL)
    else:
        open_in_app_window(CLOUD_URL)


if __name__ == "__main__":
    main()
