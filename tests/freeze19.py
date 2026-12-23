"""Capture isolated stage snapshots. Run before editing and again after changes."""
from pathlib import Path
import shutil,sys
root=Path(__file__).resolve().parents[1]
v=sys.argv[1]
assert v in ('before','after')
dest=root/'.home/fresh19'/v
dest.mkdir(parents=True,exist_ok=False)
for f in [*(root/'scripts').glob('*.py'),*(root/'scripts/local_samples').glob('*')]:
    out=dest/f.relative_to(root)
    out.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(f,out)
