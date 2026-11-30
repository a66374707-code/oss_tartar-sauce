import importlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# ---------- 설정 ----------
SERVER_MODULE = "recognition_test"   # Flask app이 들어 있는 파일 이름 (.py 빼고)
HOST, PORT = "127.0.0.1", 5000
CAM_SIZE = (450, 550)                # cam 창 크기 (가로, 세로)
CAM_POS = (900, 30)                  # cam 창 위치 (화면 왼쪽 위 기준)
# --------------------------

_proc = None
_profile_dir = None
_server_module = None


def _find_browser():
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",   # Edge도 같은 옵션 지원
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _wait_for_server(timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(f"http://{HOST}:{PORT}/latest", timeout=1)
            return True
        except Exception:
            time.sleep(0.2)
    return False


def start_recognition():
    """Flask 서버를 스레드로 띄우고, 카메라 허용 없이 바로 cam 창을 연다."""
    global _proc, _profile_dir, _server_module

    _server_module = importlib.import_module(SERVER_MODULE)
    threading.Thread(
        target=lambda: _server_module.app.run(
            host=HOST, port=PORT, debug=False, use_reloader=False),
        daemon=True,
    ).start()

    if not _wait_for_server():
        raise RuntimeError(f"서버가 {PORT}번 포트에서 시작되지 않았습니다. (이미 사용 중일 수 있음)")

    browser = _find_browser()
    if browser is None:
        raise RuntimeError("크롬/엣지를 찾지 못했습니다. _find_browser의 경로를 확인하세요.")

    _profile_dir = tempfile.mkdtemp()
    _proc = subprocess.Popen([
        browser,
        f"--app=http://{HOST}:{PORT}",
        f"--window-size={CAM_SIZE[0]},{CAM_SIZE[1]}",
        f"--window-position={CAM_POS[0]},{CAM_POS[1]}",
        "--use-fake-ui-for-media-stream",      # 카메라 허용창 자동 승인 (실제 카메라 사용)
        "--test-type",
        f"--user-data-dir={_profile_dir}",     # 새 프로세스로 실행해서 옵션이 확실히 적용되게 함
    ])
    return _proc


def stop_recognition():
    global _proc, _profile_dir
    if _proc is not None:
        _proc.terminate()
        _proc = None
    if _profile_dir:
        shutil.rmtree(_profile_dir, ignore_errors=True)
        _profile_dir = None


def get_result():
    """{'zone': 1~9 또는 None, 'confidence': 0~1}"""
    return dict(_server_module.latest_result)


def get_zone():
    return _server_module.latest_result["zone"]


# ---------------- 단독 시험용 ----------------
if __name__ == "__main__":
    import tkinter as tk

    start_recognition()

    root = tk.Tk()
    root.title("인식 시험")
    root.geometry("330x380+30+30")

    grid = tk.Frame(root)
    grid.pack(pady=10)
    cells = {}
    for z in range(1, 10):
        lb = tk.Label(grid, text=str(z), width=6, height=3, relief="ridge",
                      bg="white", font=("맑은 고딕", 16))
        lb.grid(row=(z - 1) // 3, column=(z - 1) % 3)
        cells[z] = lb

    info = tk.Label(root, text="인식 대기 중...", font=("맑은 고딕", 12))
    info.pack(pady=5)

    last = {"zone": None}

    def poll():
        r = get_result()
        zone = r["zone"]
        for z, lb in cells.items():
            lb.config(bg="lightgreen" if z == zone else "white")
        if zone is None:
            info.config(text=f"인식 없음 (신뢰도 {r['confidence'] * 100:.0f}%)")
        else:
            info.config(text=f"인식 구역: {zone}  (신뢰도 {r['confidence'] * 100:.0f}%)")
        if zone != last["zone"]:
            print("구역 변경:", last["zone"], "->", zone)
            last["zone"] = zone
        root.after(50, poll)

    def on_close():
        stop_recognition()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    poll()
    root.mainloop()