"""The local launcher stays on loopback. Only the dedicated dev container opts in."""
import os
from pathlib import Path

HOSTED = os.getenv('CALLHARU_QUALITY_DEV') == '1'


def isolated_test():
    """Use the same isolated server as other local test and verification commands."""
    if HOSTED:
        return False
    from shared.db.sqlstore import testing
    return testing()


HOST = 'quality-dev.callharu.kr' if HOSTED else '127.0.0.1:8033'
MODEL_ROOT = (Path(__file__).resolve().parents[1] / '.models' if HOSTED else
              Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Callharu/models')
