"""Read-only imported audio, separate from evaluation runs and their database IDs."""
import re

from fastapi import HTTPException
from fastapi.responses import FileResponse

from quality import store


def clips():
    root = store.DATA_DIR / 'imported'
    if root.is_symlink():
        return
    for group, pattern in [('callback', r'[0-9]+\.wav'), ('measure', r'heami-[0-9a-f]{16}\.wav')]:
        folder = root / group
        if folder.is_symlink():
            continue
        for path in sorted(folder.glob('*.wav')):
            if re.fullmatch(pattern, path.name) and not path.is_symlink() and path.is_file():
                yield group, path


def install(app):
    @app.get('/quality/imported-audio')
    def listing():
        return [dict(group=group, name=path.name) for group, path in clips()]

    @app.get('/quality/imported-audio/{group}/{name}')
    def play(group: str, name: str):
        for kind, path in clips():
            if kind == group and path.name == name:
                return FileResponse(path, media_type='audio/wav')
        raise HTTPException(404)
