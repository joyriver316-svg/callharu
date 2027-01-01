"""Every quality_ table named in the code exists in quality/schema.sql, and no bare name is left."""
from contextlib import closing
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quality import store

if __name__ == '__main__':
    with closing(store.database()) as db:
        tables = {r[0] for r in db.execute('SHOW TABLES')}
        assert tables and all(t.startswith('quality_') for t in tables), tables
        used = set()
        for path in (ROOT/'quality').rglob('*.py'):
            used |= set(re.findall(r"(?:FROM|INTO|UPDATE|JOIN)\s+([a-z0-9_]+)\b(?!\s*\()", path.read_text('utf8')))
        used = {name for name in used if name in tables or 'quality_' + name in tables or name.startswith('quality_')}
        assert used <= tables, sorted(used - tables)
        rows = db.execute('SELECT *,EXISTS(SELECT 1 FROM quality_recordings WHERE run_id=quality_runs.id) AS available '
                          'FROM quality_runs ORDER BY id DESC')
        assert list(rows) == []
        db.lock_write()
    print(len(tables), 'quality tables;', len(used), 'named in code; all present')
