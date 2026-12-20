"""Run the comparison service and reuse a running local simulator if available."""
import socket
import subprocess
import sys
from pathlib import Path
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))   # the packages live next to this folder

def listening(port):
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1",port))==0

if __name__=="__main__":
    child=None
    try:
        if not listening(8016):
            child=subprocess.Popen([sys.executable,"-B","-m","uvicorn","admin.parking_live:app",
                                    "--host","127.0.0.1","--port","8016"],cwd=ROOT)
        print("Comparison: http://127.0.0.1:8017   Local: http://127.0.0.1:8016",flush=True)
        if not listening(8017):
            uvicorn.run("admin.compare_calls:app",host="127.0.0.1",port=8017)
        elif child:
            child.wait()
        else:
            print("Already running.")
    except KeyboardInterrupt:
        pass
    finally:
        if child and child.poll() is None:
            try:
                child.wait(timeout=6)
            except subprocess.TimeoutExpired:
                child.terminate()

