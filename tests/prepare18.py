"""Freeze only the Callharu modules and sample data needed by both benchmark workers."""
import subprocess,sys,zipfile,io,shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1]
run=root/'.home'/('run18' if '--combined' in sys.argv else 'fresh18')
baseline='c0b0bb22dd5b0fd2506b9bdf885feabeae2edbbb'
if any(run.glob('before-*.json')) or any(run.glob('after-*.json')) or any(run.glob('asr-*.json')):
    raise SystemExit('Existing results preserved. Use a separate checkout for a new run.')
run.mkdir(exist_ok=True,parents=True)
archive=subprocess.check_output(['git','archive','--format=zip',baseline,'scripts'],cwd=root)
with zipfile.ZipFile(io.BytesIO(archive)) as z:z.extractall(run/'before')
for path in [*(root/'scripts/start/local').glob('*.py'),*(root/'scripts/start/local/local_samples').glob('*')]:
    dest=run/'after/scripts'/path.relative_to(root/'scripts/start/local')
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(path,dest)
for v in ['before','after']:
    assert (run/v/'scripts/local_stream.py').read_text('utf8')==(root/'scripts/start/local/local_stream.py').read_text('utf8')
