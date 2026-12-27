"""Run from project root with Chrome and Node playwright available."""
import os, subprocess, tempfile, threading, time
from pathlib import Path
import sys
sys.path.insert(0,str(Path.cwd()))
import uvicorn

with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(DB_PATH=str(Path(tmp)/"qa.db"), GEMINI_API_KEY="", SECRET_KEY=os.urandom(32).hex())
    server=uvicorn.Server(uvicorn.Config("backend.main:app",host="127.0.0.1",port=18654,log_level="warning"))
    thread=threading.Thread(target=server.run,daemon=True)
    thread.start()
    try:
        for _ in range(900):
            if server.started: break
            time.sleep(.1)
        assert server.started
        subprocess.run(["node","tests/navigation.cjs" if "--navigation" in sys.argv else "tests/browser_smoke.cjs"],check=True)
    finally:
        server.should_exit=True
        thread.join(10)
