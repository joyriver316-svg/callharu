from pathlib import Path
from urllib.request import urlopen
import hashlib,shutil
from shared.setup_models import ROOT
BASE="https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/2365baeacb507f821a0c8120fcee3d484dba7a07/"
TARGET=ROOT/"sensevoice-ko"
HASH="c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51"
def install():
    TARGET.mkdir(exist_ok=True)
    for name in ("LICENSE","tokens.txt","model.int8.onnx"):
        file=TARGET/name
        if file.exists():continue
        tmp=TARGET/(name+".partial")
        with urlopen(BASE+name,timeout=60) as source,tmp.open("wb") as dest:
            shutil.copyfileobj(source,dest,1024*1024)
        if name.endswith("onnx"):
            with tmp.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=HASH:
                    raise ValueError("Unexpected model hash")
        tmp.replace(file)
        print(file,flush=True)
if __name__=="__main__":install()
