"""Read-only, unauthenticated smoke test for the private SSH development console."""
from http.client import HTTPConnection


def check(path, expected, marker=b'', origin=None):
    conn = HTTPConnection('127.0.0.1', 8030, timeout=10)
    try:
        conn.request('GET', path, headers={'Origin': origin} if origin else {})
        res = conn.getresponse()
        body = res.read()
        assert res.status == expected and marker in body, (path, res.status)
        return body
    finally:
        conn.close()


if __name__ == '__main__':
    check('/admin', 200, b'/admin/console.js')
    check('/__home',200,b'MariaDB callharu_dev |')
    js = check('/admin/console.js', 200)
    check('/admin/console.css', 200, b'lab-frame')
    check('/sidebar.js', 200, b'lab-return')
    check('/admin', 403, origin='http://127.0.0.1:8031')
    for path in ('/operations','/monitor','/calls','/pending','/admin/engines#budget','/admin/policies',
                 '/stream?mode=direct','/stream','/admin/local','/diagnosis','/quality','/training',
                 '/recordings','/admin/engines','/admin/policies#accounts','/admin/policies#system'):
        assert b"'"+path.encode()+b"'" in js, path
        if not path.startswith('/admin/policies'):
            check(path.split('#')[0],403)
    for path in ('/cases/state','/admin/ready'):
        check(path,403)
    print('Private admin navigation, origin and access checks passed')
