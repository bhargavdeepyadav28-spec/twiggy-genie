import subprocess,sys,os,tempfile,threading,time,uvicorn
from pathlib import Path
with tempfile.TemporaryDirectory() as directory:
    os.environ.update(APP_ENV="production",ENABLE_EVAL_TOKEN="1",ENABLE_EXTENSION_DATASET="0",
                      ENFORCE_PROFILE_BUDGET="1",DB_PATH=str(Path(directory)/"judge.db"),
                      SECRET_KEY=os.urandom(32).hex(),GEMINI_API_KEY="")
    server=uvicorn.Server(uvicorn.Config("backend.main:app",host="127.0.0.1",port=18672,log_level="warning"))
    thread=threading.Thread(target=server.run,daemon=True)
    thread.start()
    try:
        for _ in range(1200):
            if server.started or not thread.is_alive(): break
            time.sleep(.1)
        if not server.started: raise RuntimeError("Check local port 18672 and dependencies")
        subprocess.run([sys.executable,"-m","scripts.judge_check"],check=True)
    finally:
        server.should_exit=True
        thread.join(15)
