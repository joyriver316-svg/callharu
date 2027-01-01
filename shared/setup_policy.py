from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen, urlretrieve
from zipfile import ZipFile
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import tarfile
import time

from shared.setup_models import ROOT

EMBED_PATH = ROOT / "policy-embed"
WINDOWS = os.name == "nt"
SERVER = ROOT / "llama" / ("llama-server.exe" if WINDOWS else "llama-server")
LARGE_MODEL = ROOT / "qwen3-4b" / "Qwen3-4B-Q4_K_M.gguf"
SMALL_MODEL = ROOT / "qwen3-1.7b" / "Qwen3-1.7B-Q4_K_M.gguf"
# The same CPU-only build for the PC and for the Linux x64 server.
LLAMA_URL = "https://github.com/ggml-org/llama.cpp/releases/download/b13146/llama-b13146-bin-" + (
    "win-cpu-x64.zip" if WINDOWS else "ubuntu-x64.tar.gz")
LLAMA_SHA = ("8664888616ebdfbccf2c0bc0f41506631c36eaff766e220deaf40a5d8a28cdc8" if WINDOWS
             else "804a500dba2cd0096970128fa826a8ba9b60c614ec190407d6ca520183aa9dda")


def install():
    from huggingface_hub import snapshot_download

    if not SERVER.is_file():
        print("Preparing llama.cpp (CPU, x64)...", flush=True)
        ROOT.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=ROOT) as directory:
            archive = Path(directory) / "llama"
            urlretrieve(LLAMA_URL, archive)
            with archive.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != LLAMA_SHA:
                    raise ValueError("llama.cpp download checksum mismatch")
            if WINDOWS:
                with ZipFile(archive) as package:
                    package.extractall(SERVER.parent)
            else:
                # The archive keeps the program and its libraries together in one folder.
                unpacked = Path(directory) / "unpacked"
                with tarfile.open(archive) as package:
                    package.extractall(unpacked, filter="data")
                found = next(unpacked.rglob(SERVER.name)).parent
                SERVER.parent.mkdir(exist_ok=True)
                for item in found.iterdir():
                    shutil.move(item, SERVER.parent / item.name)
    policy_large = os.environ.get("CALLBOT_POLICY_MODEL") == "large"
    if (policy_large or reasoner_large()) and not LARGE_MODEL.is_file():
        print("Downloading the Qwen3 4B policy model (about 2.5 GB)...", flush=True)
        snapshot_download(
            repo_id="Qwen/Qwen3-4B-GGUF", revision="bc640142c66e1fdd12af0bd68f40445458f3869b",
            allow_patterns=[LARGE_MODEL.name], local_dir=LARGE_MODEL.parent,
        )
    if not policy_large and not SMALL_MODEL.is_file():
        print("Downloading the compact Qwen3 policy model (about 1.1 GB)...", flush=True)
        snapshot_download(
            repo_id="unsloth/Qwen3-1.7B-GGUF", revision="d7f544eead698dbd1f15126ef60b45a1e1933222",
            allow_patterns=[SMALL_MODEL.name], local_dir=SMALL_MODEL.parent,
        )
    if not (EMBED_PATH / "onnx" / "model_quint8_avx2.onnx").is_file():
        print("Downloading the local multilingual search model...", flush=True)
        snapshot_download(
            repo_id="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
            revision="e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
            allow_patterns=["tokenizer.json", "onnx/model_quint8_avx2.onnx"], local_dir=EMBED_PATH,
        )


def reasoner_large():
    """CALLBOT_REASONER_MODEL=large: the live reasoner (compact) runs Qwen3 4B instead of 1.7B."""
    return os.environ.get("CALLBOT_REASONER_MODEL") == "large"


class LocalModel:
    def __init__(self, startup_timeout=75, *, compact=False, large=None):
        if large is None:
            large = reasoner_large() if compact else os.environ.get("CALLBOT_POLICY_MODEL") == "large"
        selected = LARGE_MODEL if large else SMALL_MODEL
        self.name = "Qwen3 4B" if large else "Qwen3 1.7B"
        if not SERVER.is_file() or not selected.is_file():
            raise FileNotFoundError("Run setup_policy.py to install the local policy model.")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.token = secrets.token_urlsafe(24)
        with (SERVER.parent / f"policy-{os.getpid()}-{port}.log").open("wb") as log:
            self.process = subprocess.Popen(
                [str(SERVER), "--model", str(selected), "--host", "127.0.0.1", "--port", str(port),
                 "--ctx-size", "1024" if compact else "4096", "--parallel", "1", "--threads", "5", "--n-gpu-layers", "0",
                 "--no-webui", "--jinja", "--reasoning", "off", "--api-key", self.token],
                stdout=log, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        try:
            if WINDOWS:
                from shared.windows_model_job import attach
                attach(self.process)
            deadline = time.monotonic() + startup_timeout
            while time.monotonic() < deadline and self.process.poll() is None:
                try:
                    with urlopen(self.url + "/health", timeout=1) as response:
                        if json.load(response).get("status") == "ok":
                            return
                except OSError:
                    time.sleep(.25)
            raise RuntimeError("Local language model failed to start. See .models/llama/policy-*.log.")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()


if __name__ == "__main__":
    install()
