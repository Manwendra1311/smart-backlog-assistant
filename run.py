"""One-command launcher: python run.py

Creates a virtual environment, installs dependencies, creates .env on first
run, then serves the app on localhost and opens a browser.
"""
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def install() -> None:
    requirements = ROOT / "requirements.txt"
    marker = VENV / "installed.txt"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    if PYTHON.exists() and marker.exists() and marker.read_text() == digest:
        return
    print("First run: installing dependencies into .venv ...")
    venv.create(VENV, with_pip=True)
    subprocess.check_call([str(PYTHON), "-m", "pip", "install", "-q", "-r", str(requirements)])
    marker.write_text(digest)


def free_port(first: int = 8000) -> int:
    for port in range(first, first + 20):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) != 0:
                return port
    sys.exit("Ports 8000 to 8019 are all in use.")


def open_when_ready(port: int) -> None:
    for _ in range(60):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                webbrowser.open(f"http://localhost:{port}")
                return
        time.sleep(0.5)


def main() -> None:
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11 or newer is required.")
    try:
        install()
    except subprocess.CalledProcessError:
        sys.exit("Installing dependencies failed. Check your internet connection and try again.")
    if not (ROOT / ".env").exists():
        shutil.copy(ROOT / ".env.example", ROOT / ".env")
        print("Created .env. Add a GEMINI_API_KEY or ANTHROPIC_API_KEY there to use AI.")
    port = free_port()
    print(f"\nSmart Backlog Assistant: http://localhost:{port}  (Ctrl+C to stop)\n")
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_when_ready, args=(port,), daemon=True).start()
    try:
        # 127.0.0.1 keeps the app private to this computer.
        subprocess.call([str(PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                         "--port", str(port)], cwd=ROOT)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
