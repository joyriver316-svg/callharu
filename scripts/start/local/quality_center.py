"""Double-click entry point for the local quality center and shared development DB."""
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path
import sys
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import pymysql
import uvicorn

from quality.environment import HOST
from quality.mariadb import database

URL = f'http://{HOST}/'


def running():
    with closing(HTTPConnection(HOST, timeout=3)) as client:
        try:
            client.request('GET', '/')
            response = client.getresponse()
            if response.status == 200 and b'/portal/center.js' in response.read(65536):
                return True
        except ConnectionRefusedError:
            return False
        except (OSError, HTTPException):
            pass
    raise SystemExit('8033 포트가 다른 프로그램에서 사용 중이거나 응답하지 않습니다.')


def open_center():
    print(URL, flush=True)
    if not webbrowser.open(URL):
        print('브라우저 주소창에 위 주소를 입력하세요.')


class QualityServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets)
        if self.started:
            open_center()


def main():
    if HOST != '127.0.0.1:8033':
        raise SystemExit('로컬 품질센터 설정을 확인하세요.')
    existing = running()
    print('개발 MariaDB SSH 터널을 확인합니다...', flush=True)
    try:
        db = database()
        with closing(db.connection):
            db.execute('SELECT id FROM quality_writer WHERE id=1').fetchone()
    except (OSError, pymysql.MySQLError, RuntimeError) as error:
        raise SystemExit(f'개발 MariaDB 연결 실패 ({type(error).__name__}). SSH 연결과 개발 DB 설정을 확인하세요.') from None
    print('개발 DB 연결 완료 (127.0.0.1:33309 → callharu_dev)', flush=True)
    if existing:
        open_center()
        return
    from quality.server import app
    config = uvicorn.Config(app, host='127.0.0.1', port=8033, access_log=False, ws_max_size=8192)
    QualityServer(config).run()


if __name__ == '__main__':
    main()
