"""The measuring store: a project of its own with a service code of its own (stage0-plan 6.1).

  python -m measure.store add < bundle.json      make it, or bring it up to date (the suite names the code)
  python -m measure.store show                   the measuring stores in this database
  python -m measure.store remove 9901            take the code away and switch the project off

Reference calls dial this code and no other, so nothing they do lands in a real store's call
list, statistics or follow-ups. The project is built the way the customer app's "apply to the
phone" builds one (scripts/local_admin.update_line): the store's rules as one document, "topic ·
answer" per line, the default answer profile. Two things are left out on purpose: the store
account (shop_lines) and the app snapshot, which is what connects a phone project to a store's
booking calendar. Without them a reference call can never make a booking.

Every project made here carries SITE as its site, which is how the tools recognize one and why
they refuse any other project's code.

Run it where the phone service runs (docker exec into its container). A developer's PC is
configured for the same shared database, so from the command line it refuses to run on Windows.
"""
import json
import sys
from unittest.mock import patch

SITE = "콜하루 속도 측정"
DOCUMENT, KIND = "매장 상담 자료", "운영 안내"


def clauses(store):
    return [dict(place="가게 안내 %d" % i, text="%s · %s" % (topic, answer)) for i, (topic, answer) in enumerate(store["rules"], 1)]


def owner(db, code):
    """The project a code answers for and whether it is a measuring store: (id, True/False), or None."""
    row = db.execute("SELECT p.id,p.site FROM service_codes s JOIN projects p ON p.id=s.project WHERE s.code=?", (code,)).fetchone()
    return (row[0], row[1] == SITE) if row else None


def add(code, store):
    """Returns the project id. Storing the same rules again changes nothing."""
    from shared.auth import policy_access as access
    from admin.policies import policy_center as c
    from phone.inbound import service_codes as codes
    if not codes.valid(code):
        raise ValueError("the service code is four digits")
    if not store.get("rules") or not store.get("shop") or not store.get("sector"):
        raise ValueError("the store needs shop, sector and rules")
    with c.connection(True) as db:
        codes.migrate(db)   # a first code here must not look like "no codes yet" to the default project
        found = owner(db, code)
        if found and not found[1]:
            raise ValueError("code %s belongs to project %s, which is not a measuring store" % (code, found[0]))
        args = (store["shop"], SITE, store["sector"], store.get("greeting") or "안녕하세요. %s입니다." % store["shop"])
        row = db.execute("SELECT id FROM projects WHERE company=? AND site=? AND category=?", args[:3]).fetchone()
        if found and row and row[0] != found[0]:
            raise ValueError("code %s already answers for another measuring store (project %s)" % (code, found[0]))
        if row:
            pid = row[0]
            db.execute("UPDATE projects SET greeting=?,active=1 WHERE id=?", (args[3], pid))
            db.execute("DELETE FROM trash WHERE project=?", (pid,))
        else:
            pid = db.execute("INSERT INTO projects(company,site,category,greeting) VALUES(?,?,?,?)", args).lastrowid
        db.execute("INSERT OR REPLACE INTO profiles VALUES(?,?)",
                   (pid, json.dumps(c.validate_profile(dict(c.DEFAULT_PROFILE, closing=store.get("closing", ""))))))
        wanted = clauses(store)
        live = db.execute("SELECT clauses FROM documents WHERE project=? AND name=? AND kind=? AND state='적용 중'",
                          (pid, DOCUMENT, KIND)).fetchone()
        if not live or json.loads(live[0]) != wanted:
            # Rules stored from a signed-in page go live at once; that is the state the app leaves.
            with patch.object(access, "immediate", lambda: True):
                c.store_in(db, pid, DOCUMENT, KIND, json.dumps(wanted, ensure_ascii=False).encode(), wanted)
        db.execute("DELETE FROM service_codes WHERE project=?", (pid,))
        db.execute("INSERT INTO service_codes(code,project,handler,note) VALUES(?,?,'local',?)", (code, pid, SITE))
        return pid


def remove(code):
    from admin.policies import policy_center as c
    with c.connection(True) as db:
        found = owner(db, code)
        if not found:
            return None
        if not found[1]:
            raise ValueError("code %s belongs to project %s, which is not a measuring store" % (code, found[0]))
        db.execute("DELETE FROM service_codes WHERE code=?", (code,))
        db.execute("UPDATE projects SET active=0 WHERE id=?", (found[0],))
        return found[0]


def show():
    from admin.policies import policy_center as c
    with c.connection() as db:
        return [dict(row) for row in db.execute(
            """SELECT p.id,p.company,p.category,p.active,s.code,
                 (SELECT count(*) FROM customer_calls k WHERE k.project=p.id) calls
               FROM projects p LEFT JOIN service_codes s ON s.project=p.id WHERE p.site=? ORDER BY p.id""", (SITE,))]


def server_only():
    if sys.platform == "win32":
        sys.exit("Nothing done: run this inside the phone service's container, not on a PC. "
                 "A PC's settings point at the shared database.")


if __name__ == "__main__":
    server_only()
    command, *rest = sys.argv[1:] or [""]
    try:
        if command == "add" and not rest:
            suite = json.load(sys.stdin)["suite"]
            pid = add(suite["code"], suite["store"])
            print("measuring store ready: project %d answers code %s" % (pid, suite["code"]))
        elif command == "remove" and len(rest) == 1:
            pid = remove(rest[0])
            print("no such code" if pid is None else "code %s removed, project %d switched off (its calls are kept)" % (rest[0], pid))
        elif command == "show":
            for row in show():
                print("project %(id)s  %(company)s (%(category)s)  code %(code)s  active %(active)s  calls %(calls)s" % row)
        else:
            sys.exit(__doc__)
    except ValueError as error:
        sys.exit("Nothing changed: %s" % error)
