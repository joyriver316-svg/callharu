"""Capture isolated stage snapshots. Run before editing and again after changes."""
from pathlib import Path
import shutil,sys
root=Path(__file__).resolve().parents[1]
v=sys.argv[1]
assert v in ('before','after')
dest=root/'.home/fresh20'/v
dest.mkdir(parents=True,exist_ok=False)
for f in [*(root/'scripts/start/local').glob('*.py'),*(root/'scripts/start/local/local_samples').glob('*')]:
    out=dest/'scripts'/f.relative_to(root/'scripts/start/local')
    out.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(f,out)
