"""Service codes: the four digits a caller keys in to choose which project answers.

One phone number carries several services. Each code names a project, and the project holds
everything the answering pipeline uses (greeting, voice, policy documents, call limit).

  python -m phone.inbound.service_codes list
  python -m phone.inbound.service_codes add 1234 2 "가을여행사"
  python -m phone.inbound.service_codes remove 1234

The single project that used to answer every call (CG_KAT_PROJECT) is moved to one default
code the first time the table is read while empty: CG_KAT_DEFAULT_CODE, or 0000.
"""
import os
import re
import sys

SCHEMA = """
CREATE TABLE IF NOT EXISTS service_codes(code TEXT PRIMARY KEY, project INTEGER NOT NULL,
 handler TEXT NOT NULL, note TEXT NOT NULL);
"""
DIGITS = 4
FIELDS = ("code", "project", "handler", "note")


def valid(code):
    return isinstance(code, str) and bool(re.fullmatch("[0-9]{%d}" % DIGITS, code))


def default():
    code = os.getenv("CG_KAT_DEFAULT_CODE", "").strip()
    return code if valid(code) else "0" * DIGITS


def migrate(db):
    """Give the project that answered every call a code, once, while no code exists."""
    pid = os.getenv("CG_KAT_PROJECT", "").strip()
    if pid.isdigit() and int(pid) and not db.execute("SELECT 1 FROM service_codes LIMIT 1").fetchone():
        db.execute("INSERT INTO service_codes(code,project,handler,note) VALUES(?,?,'local',?)",
                   (default(), int(pid), "CG_KAT_PROJECT에서 이관"))
        return True
    return False


def find(code):
    """The service for a code, or None."""
    from admin.policies import policy_center as c
    if not valid(code):
        return None
    with c.connection(True) as db:
        migrate(db)
        row = db.execute("SELECT code,project,handler,note FROM service_codes WHERE code=?", (code,)).fetchone()
    return dict(zip(FIELDS, row)) if row else None


def listing():
    from admin.policies import policy_center as c
    with c.connection(True) as db:
        migrate(db)
        return [dict(zip(FIELDS, row)) for row in
                db.execute("SELECT code,project,handler,note FROM service_codes ORDER BY code")]


def add(code, pid, note="", handler="local"):
    from admin.policies import policy_center as c
    if not valid(code):
        raise ValueError("서비스 코드는 숫자 %d자리여야 합니다." % DIGITS)
    with c.connection(True) as db:
        migrate(db)
        if not db.execute("SELECT 1 FROM projects WHERE id=? AND id NOT IN (SELECT project FROM trash)", (pid,)).fetchone():
            raise ValueError("프로젝트 %s을(를) 찾을 수 없습니다." % pid)
        db.execute("INSERT OR REPLACE INTO service_codes(code,project,handler,note) VALUES(?,?,?,?)",
                   (code, pid, handler, note))


def remove(code):
    from admin.policies import policy_center as c
    with c.connection(True) as db:
        return bool(db.execute("DELETE FROM service_codes WHERE code=?", (code,)).rowcount)


def main(args):
    if args[:1] == ["add"] and len(args) in (3, 4) and args[2].isdigit():
        try:
            add(args[1], int(args[2]), args[3] if len(args) == 4 else "")
        except ValueError as error:
            return str(error)
    elif args[:1] == ["remove"] and len(args) == 2:
        if not remove(args[1]):
            return "등록되지 않은 코드입니다."
    elif args != ["list"]:
        return __doc__
    for row in listing():
        print("%(code)s  프로젝트 %(project)s  %(handler)s  %(note)s" % row)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
