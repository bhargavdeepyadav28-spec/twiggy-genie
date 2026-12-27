import subprocess, sys, pathlib

def test_offline_conversations():
    root = pathlib.Path(__file__).parent.parent
    r = subprocess.run([sys.executable, "-m", "evals.run_conversations"], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"}, timeout=240)
    assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout[-1500:]
