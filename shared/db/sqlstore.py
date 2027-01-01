"""MariaDB storage. Paths identify logical table groups, never files to open."""
import pymysql
from shared.db import sandbox
import hashlib
import os
import re
import sys
import secrets
import threading
import time
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]   # the repository: data/ and .env
DATA=ROOT/"data"
KEYS=("CG_DB_HOST","CG_DB_PORT","CG_DB_NAME","CG_DB_USER","CG_DB_PASSWORD")
SERVER="175.126.146.186"   # the one MariaDB. On the server CG_DB_HOST names the same one from inside (compose.yaml)
WRITER="callharu-writer"
IDLE=60                    # seconds a pooled connection is trusted without a ping
# Files whose tables share names with another file's: in the one database each gets a prefix.
PREFIXES={"policy_center":"admin_","callharu-beta":"portal_"}

def settings():
    env={k:os.environ[k] for k in KEYS if os.environ.get(k)}
    file=ROOT/".env"
    if file.exists():   # the environment wins over the file
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            key,_,value=line.strip().partition("=")
            if key.strip() in KEYS and value.strip():
                env.setdefault(key.strip(),value.strip())
    return dict(host=env.get("CG_DB_HOST",SERVER),port=int(env.get("CG_DB_PORT",3306)),database=env.get("CG_DB_NAME","callharu"),
                user=env.get("CG_DB_USER","callharu"),password=env.get("CG_DB_PASSWORD",""))

def testing():
    main = Path(getattr(sys.modules.get("__main__"),"__file__",None) or sys.argv[0] or "")
    return ("pytest" in sys.modules or main.name.startswith(("test_", "verify_", "bench_"))
            or main.parent.name in ("tests","unittest") or os.getenv('CALLHARU_TEST')=='1')


local_binding = None
OperationalError = pymysql.OperationalError
IntegrityError = pymysql.IntegrityError
Error = pymysql.MySQLError


def target(path):
    """Resolve an explicit app binding or a separate, per-test MariaDB schema."""
    path=Path(path).resolve()
    prefix=PREFIXES.get(path.name,"")
    if local_binding:
        directory,cfg=local_binding
        if path.parent==directory:
            return dict(cfg,prefix=prefix)
        if path.parent==DATA.resolve():
            raise RuntimeError('Server storage blocked by local development mode')
    if testing() or path.parent != DATA.resolve():
        return dict(sandbox.allocate(path),prefix=prefix)
    cfg=settings()
    if not cfg['password']:
        # The PC uses the same private SSH route as the local portal.
        from scripts.start.local import dev_maria
        dev_maria.ensure_server()
        cfg=dev_maria.config()
    return dict(cfg,prefix=prefix)


def connect(path,timeout=10):
    return Maria(target(path),timeout)


def temporary():
    """One isolated server schema, removed when its owner closes."""
    return Maria(dict(sandbox.allocate(), ephemeral=True))


def preview(path):
    """The booking rehearsal uses connection-private tables in MariaDB."""
    return Maria(dict(target(path),prefix='preview_'+secrets.token_hex(5)+'_',preview=True))


def shared():
    return True


def present(path):
    path=Path(path).resolve()
    if local_binding and path.parent==local_binding[0]:
        return True
    if testing() or path.parent!=DATA.resolve():
        return sandbox.exists(path)
    return True


def reader(path,timeout=10):
    return connect(path,timeout)


def has(db,table):
    return bool(db.run("SELECT 1 FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name=%s",
                       (db.prefix+table,)).fetchone())


def columns(db,table):
    return db.run("SELECT ordinal_position-1,column_name,column_type FROM information_schema.columns WHERE table_schema=DATABASE() "
                  "AND table_name=%s AND column_name!='rowid' AND column_name NOT LIKE %s ORDER BY ordinal_position",
                  (db.prefix+table,"%\\_on"))


# Convert the application's schema declarations and parameter markers to MariaDB.
NOW="NOW()"
REWRITES=[(re.compile(p,re.I|re.S),r) for p,r in (
    (r"datetime\(\s*'now'\s*,\s*'(?:localtime|\+9 hours)'\s*\)",NOW),
    (r"strftime\(\s*'%Y-%m-%d %H:%M:%S'\s*,\s*'now'\s*,\s*'\+9 hours'\s*\)",NOW),
    (r"strftime\(\s*'%s'\s*,\s*'now'\s*,\s*'-(\d+) days'\s*\)",r"(UNIX_TIMESTAMP()-\1*86400)"),
    (r"strftime\(\s*'%s'\s*,\s*'now'\s*\)","UNIX_TIMESTAMP()"),
    (r"\bunixepoch\(\)","UNIX_TIMESTAMP()"),
    (r"datetime\(([^()']+),\s*'unixepoch'\s*,\s*'\+9 hours'\s*\)",r"CAST(FROM_UNIXTIME(\1) AS CHAR)"),
    (r"printf\(\s*'PRJ-%06d'\s*,\s*([\w.]+)\s*\)",r"CONCAT('PRJ-',LPAD(\1,6,'0'))"),
    (r"\bINSERT\s+OR\s+REPLACE\s+INTO\b","REPLACE INTO"),
    (r"\bINSERT\s+OR\s+IGNORE\s+INTO\b","INSERT IGNORE INTO"),
    (r"\bLIMIT\s+-1\b","LIMIT 18446744073709551615"),
    (r"\bAS\s+TEXT\s*\)","AS CHAR)"),   # CAST(x AS TEXT)
    (r"\bCOLLATE\s+BINARY\b","COLLATE utf8mb4_bin"),
    (r"\bCOLLATE\s+NOCASE\b","COLLATE utf8mb4_general_ci"),
    (r"\brandomblob\(","RANDOM_BYTES("),
    # JSON true is the text 'true' here, where the application expects 1.
    (r"\bjson_extract\(([^()]*)\)\s*=\s*1\b",r"JSON_EXTRACT(\1) IN ('true','1')"),
    (r"\bjson_type\(([^(),]+),([^()]*)\)",r"JSON_TYPE(JSON_EXTRACT(\1,\2))"),
    (r"\bjson\(",r"JSON_COMPACT("),
    # LAG takes no value for "no earlier row" here.
    (r"\blag\(\s*([\w.]+)\s*,\s*(\d+)\s*,\s*('[^']*'|[\w.]+)\s*\)\s*OVER\s*\(([^()]*)\)",r"COALESCE(LAG(\1,\2) OVER(\4),\3)"),
)]
UPSERT=re.compile(r"\bON\s+CONFLICT\s*\([^)]*\)\s*DO\s+UPDATE\s+SET\b",re.I)
SKIP=re.compile(r"\bINSERT\s+INTO\b(.*?)\bON\s+CONFLICT\s*(?:\([^)]*\)\s*)?DO\s+NOTHING\b",re.I|re.S)
LITERAL=re.compile(r"('(?:[^']|'')*')")
NAMED=re.compile(r"(?<![\w:]):([A-Za-z_]\w*)")   # :name parameters

def functions(sql):
    for pattern,new in REWRITES:
        sql=pattern.sub(new,sql)
    head,found,tail=UPSERT.split(sql,1)[0],UPSERT.search(sql),""
    if found:
        tail=re.sub(r"\bexcluded\.(\w+)",r"VALUES(\1)",sql[found.end():],flags=re.I)
        sql=head+"ON DUPLICATE KEY UPDATE"+tail
    return SKIP.sub(r"INSERT IGNORE INTO\1",sql)

@lru_cache(maxsize=2048)
def translate(sql):
    parts=LITERAL.split(functions(sql.strip().rstrip(";")))
    for i,part in enumerate(parts):
        part=part.replace("%","%%")
        parts[i]=part if i%2 else NAMED.sub(r"%(\1)s",part.replace("?","%s"))
    return "".join(parts)

TYPES=dict(INTEGER="BIGINT",REAL="DOUBLE",BLOB="LONGBLOB")
TABLE=re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s*\((.*)\)\s*$",re.I|re.S)
INDEX=re.compile(r"CREATE\s+(UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+(\w+)\s+ON\s+(\w+)\s*\(([^)]*)\)\s*(?:WHERE\s+(.*))?$",re.I|re.S)
TRIGGER=re.compile(r"CREATE\s+TRIGGER\s+IF\s+NOT\s+EXISTS\s+(\w+)\s+AFTER\s+(INSERT|DELETE|UPDATE)(?:\s+OF\s+([\w,\s]+?))?\s+ON\s+(\w+)"
                   r"(?:\s+WHEN\s+(.*?))?\s+BEGIN\s+(.*?);?\s*END\s*$",re.I|re.S)

def rename(sql,prefix,tables):
    """The statement with this file's table names carrying its prefix. Text in quotes is left alone."""
    if not prefix or not tables:
        return sql
    name=re.compile(r"(?<![\w.`])(?:"+"|".join(sorted(map(re.escape,tables),key=len,reverse=True))+r")(?![\w`])",re.I)
    parts=LITERAL.split(sql)
    return "".join(part if i%2 else name.sub(lambda m:prefix+m[0],part) for i,part in enumerate(parts))

def pieces(text):
    """Split on commas that are not inside brackets."""
    depth,start,out=0,0,[]
    for i,ch in enumerate(text):
        depth+=(ch=="(")-(ch==")")
        if ch=="," and not depth:
            out.append(text[start:i]); start=i+1
    return [p.strip() for p in [*out,text[start:]] if p.strip()]

def statements(script):
    out,buffer=[],""
    for chunk in script.split(";"):
        buffer+=chunk
        if re.search(r"\bCREATE\s+TRIGGER\b",buffer,re.I) and not re.search(r"\bEND\s*$",buffer,re.I):
            buffer+=";"
            continue
        if buffer.strip():
            out.append(buffer.strip())
        buffer=""
    return out

def names(columns):
    return {c.split()[0].lower() for c in pieces(columns)}

def tables(script):
    return {found[1].lower() for found in map(TABLE.match,statements(script)) if found}

def schema(script,prefix=""):
    """MariaDB statements that create what this application schema creates."""
    items=statements(script)
    keyed={}
    for item in items:
        found=INDEX.match(item)
        if found:
            keyed.setdefault(found[3].lower(),set()).update(names(found[4]))
    out=[]
    for item in items:
        table,index,trigger=TABLE.match(item),INDEX.match(item),TRIGGER.match(item)
        if table:
            out.append(create(table[1],pieces(table[2]),keyed.get(table[1].lower(),set())))
        elif index and index[5]:
            # A partial unique index: uniqueness applies only while the condition holds.
            flag=index[2]+"_on"
            out.append(f"ALTER TABLE {index[3]} ADD COLUMN IF NOT EXISTS {flag} TINYINT AS (IF({index[5]},1,NULL)) PERSISTENT INVISIBLE")
            out.append(f"CREATE {index[1] or ''}INDEX IF NOT EXISTS {index[2]} ON {index[3]}({index[4]},{flag})")
        elif trigger:
            # UPDATE OF names the columns a statement sets, which MariaDB cannot see: its own condition
            # decides when there is one, and otherwise a change in one of those columns does.
            when=trigger[5]
            if not when and trigger[3]:
                when="NOT ("+" AND ".join(f"NEW.{c}<=>OLD.{c}" for c in sorted(names(trigger[3])))+")"
            body=functions(trigger[6])+";"
            if when:
                body=f"IF {functions(when)} THEN {body} END IF;"
            out.append(f"CREATE TRIGGER IF NOT EXISTS {prefix}{trigger[1]} AFTER {trigger[2].upper()} ON {trigger[4]} FOR EACH ROW BEGIN {body} END")
        else:
            out.append(functions(item))
    return out

def create(name,parts,keyed):
    keyed=set(keyed)
    for part in parts:
        found=re.match(r"(?:PRIMARY\s+KEY|UNIQUE)\s*\((.*)\)$",part,re.I)
        if found:
            keyed|=names(found[1])
    lines,numbered=[],None
    for part in parts:
        if re.match(r"(?:PRIMARY\s+KEY|UNIQUE)\s*\(",part,re.I):
            lines.append(part)
            continue
        column,kind,*rest=part.split(None,2)
        column=column.strip("`")  # Keep quoted names intact when we quote all columns below.
        rest=functions(rest[0]) if rest else ""
        inline=bool(re.search(r"\b(PRIMARY\s+KEY|UNIQUE)\b",rest,re.I))
        if kind.upper()=="TEXT":
            kind="VARCHAR(190)" if inline or column.lower() in keyed else "LONGTEXT"
        elif kind.upper()=="INTEGER" and re.search(r"\bPRIMARY\s+KEY\b",rest,re.I):
            kind,numbered="BIGINT",column
            # A key that points at another table's row (PRIMARY KEY REFERENCES t(id)): the previous schema does
            # not enforce the reference here, and MariaDB accepts nothing after it.
            rest=re.sub(r"\s*\bREFERENCES\s+\w+\s*\([^)]*\)(?:\s+ON\s+(?:DELETE|UPDATE)\s+(?:CASCADE|RESTRICT|SET\s+NULL|NO\s+ACTION))*","",rest,flags=re.I)
            rest=re.sub(r"\s*\bAUTOINCREMENT\b","",rest,flags=re.I)
            if not re.search(r"\bCHECK\s*\(",rest,re.I):   # a checked key is given its value, never numbered
                rest+=" AUTO_INCREMENT"
        else:
            kind=TYPES.get(kind.upper(),kind)
        rest=re.sub(r"\bCOLLATE\s+NOCASE\b","COLLATE utf8mb4_general_ci",rest,flags=re.I)
        lines.append(f"`{column}` {kind} {rest}".rstrip())
    # Stable ordering key, for ORDER BY rowid: the integer key itself, or a hidden counter.
    if numbered:
        lines.append(f"rowid BIGINT AS (`{numbered}`) VIRTUAL INVISIBLE")
    else:
        lines+=["rowid BIGINT NOT NULL AUTO_INCREMENT INVISIBLE","UNIQUE KEY rowid(rowid)"]
    return f"CREATE TABLE IF NOT EXISTS {name}({','.join(lines)}) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin"

# ---- MariaDB connection over PyMySQL ----

class Row(tuple):
    """A result row: a tuple that also answers to column names."""
    def __new__(cls,values,index):
        row=super().__new__(cls,values)
        row.index=index
        return row
    def __getitem__(self,key):
        if isinstance(key,str):
            return tuple.__getitem__(self,self.index[key.lower()])
        return tuple.__getitem__(self,key)
    def keys(self):
        return list(self.index)

def plain(value):
    if isinstance(value,Decimal):
        return int(value) if value==value.to_integral_value() else float(value)
    return value

class Result:
    def __init__(self,cursor):
        self.cursor=cursor
        self.lastrowid=cursor.lastrowid
        self.rowcount=cursor.rowcount
        self.index={}
        for i,column in enumerate(cursor.description or ()):
            self.index.setdefault(column[0].lower(),i)
    def row(self,values):
        return None if values is None else Row(map(plain,values),self.index)
    def fetchone(self):
        return self.row(self.cursor.fetchone())
    def fetchall(self):
        return [self.row(v) for v in self.cursor.fetchall()]
    def __iter__(self):
        return iter(self.fetchall())

POOL={}          # settings key -> idle (connection, last used)
READY=set()      # (database, schema digest) already created by this process
NAMES={}         # (database, prefix) -> the prefixed tables' names in the application
GUARD=threading.Lock()

def failure(error):
    import pymysql
    kind=IntegrityError if isinstance(error,pymysql.err.IntegrityError) else OperationalError
    return kind(str(error.args[-1] if error.args else error))

class Maria:

    def __init__(self,cfg,timeout=10):
        import pymysql
        self.total_changes=0
        self.errors=pymysql.MySQLError
        self.cfg,self.timeout,self.locked,self.raw=cfg,int(timeout),False,None
        self.key=(cfg["host"],cfg["port"],cfg["user"],cfg["database"])
        self.prefix=cfg.get("prefix","")
        self.lock=WRITER+":"+cfg["database"]+":"+self.prefix
        with GUARD:
            idle=POOL.setdefault(self.key,[])
            while idle and self.raw is None and not cfg.get('preview'):
                raw,used=idle.pop()
                try:
                    if time.monotonic()-used>IDLE:
                        raw.ping(reconnect=False)
                    self.raw=raw
                except Exception:
                    pass
        if self.raw is None:
            self.raw=self.open(pymysql)

    def open(self,pymysql):
        cfg=self.cfg
        options=dict(host=cfg["host"],port=cfg["port"],user=cfg["user"],password=cfg["password"],charset="utf8mb4",
                     connect_timeout=10,read_timeout=120,write_timeout=120,autocommit=True,
                     binary_prefix=True,client_flag=pymysql.constants.CLIENT.FOUND_ROWS,
                     init_command="SET SESSION time_zone='+09:00',sql_mode=CONCAT(@@sql_mode,',PIPES_AS_CONCAT,NO_AUTO_VALUE_ON_ZERO')")
        try:
            return pymysql.connect(database=cfg["database"],**options)
        except self.errors as error:
            raise failure(error) from None

    def run(self,sql,args=(),many=False):
        cursor=self.raw.cursor()
        try:
            (cursor.executemany if many else cursor.execute)(sql,list(args) if many else args if isinstance(args,dict) else tuple(args))
        except self.errors as error:
            raise failure(error) from None
        if cursor.description is None:
            self.total_changes+=max(cursor.rowcount,0)
        return Result(cursor)

    def execute(self,sql,args=()):
        head=sql.strip().upper()
        if head.startswith("BEGIN"):
            if "IMMEDIATE" in head and not self.locked:
                if self.run("SELECT GET_LOCK(%s,%s)",(self.lock,self.timeout)).fetchone()[0]!=1:
                    raise OperationalError("database is locked")
                self.locked=True
            return self.run("START TRANSACTION")
        if head.startswith("CREATE "):
            self.executescript(sql)
            return self.run("DO 0")
        if head.startswith("RELEASE ") and not head.startswith("RELEASE SAVEPOINT "):
            sql="RELEASE SAVEPOINT "+sql.split(None,1)[1]
        return self.run(self.statement(sql),args)

    def executemany(self,sql,rows):
        rows=list(rows)
        return self.run(self.statement(sql),rows,True) if rows else self.run("DO 0")

    def named(self):
        """The tables that carry this connection's prefix, by their names in the application."""
        if not self.prefix:
            return frozenset()
        mark=(self.key,self.prefix)
        if self.cfg.get('preview'):
            return NAMES.get(mark,frozenset())
        if mark not in NAMES:
            NAMES[mark]=frozenset(row[0][len(self.prefix):].lower() for row in self.run(
                "SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE() AND LEFT(table_name,%s)=%s",
                (len(self.prefix),self.prefix)).fetchall())
        return NAMES[mark]

    def statement(self,sql):
        return translate(rename(sql,self.prefix,self.named()) if self.prefix else sql)

    def executescript(self,script):
        mark=(self.key,self.prefix,hashlib.sha256(script.encode()).hexdigest())
        if mark in READY:
            return
        if self.prefix:
            NAMES[(self.key,self.prefix)]=self.named()|tables(script)
            script=rename(script,self.prefix,self.named())
        for statement in schema(script,self.prefix):
            if self.cfg.get("preview"):
                if statement.startswith("CREATE TABLE "):
                    statement=statement.replace("CREATE TABLE ","CREATE TEMPORARY TABLE ",1)
                elif not statement.startswith(("CREATE INDEX ","CREATE UNIQUE INDEX ","ALTER TABLE ")):
                    raise ValueError("Unexpected preview schema statement")
            try:
                self.run(statement.replace("%","%%"))
            except OperationalError:
                shorter=self.prefixed(statement)
                if not shorter:
                    raise
                self.run(shorter.replace("%","%%"))
        READY.add(mark)

    def prefixed(self,statement):
        """The same index over the first 190 characters of its long text columns, or None.

        A new index on a table created earlier finds its TEXT columns stored as LONGTEXT, which
        MariaDB cannot index whole. Unique indexes are left alone: a prefix would change their meaning.
        """
        found=re.match(r"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS\s+(\w+)\s+ON\s+(\w+)\s*\(([^()]*)\)\s*$",statement,re.I)
        if not found:
            return None
        long={row[0].lower() for row in self.run("SELECT column_name FROM information_schema.columns WHERE table_schema=%s "
              "AND table_name=%s AND data_type IN ('tinytext','text','mediumtext','longtext')",(self.cfg["database"],found[2])).fetchall()}
        columns=[c.strip() for c in found[3].split(",")]
        if not long&{c.split()[0].lower() for c in columns}:
            return None
        columns=[re.sub(r"^(\w+)",r"\1(190)",c) if c.split()[0].lower() in long else c for c in columns]
        return f"CREATE INDEX IF NOT EXISTS {found[1]} ON {found[2]}({','.join(columns)})"

    def unlock(self):
        if self.locked:
            self.locked=False
            self.run("SELECT RELEASE_LOCK(%s)",(self.lock,))

    def commit(self):
        try:
            self.raw.commit()
        except self.errors as error:
            raise failure(error) from None
        finally:
            self.unlock()

    def rollback(self):
        self.raw.rollback()
        self.unlock()

    def close(self):
        raw,self.raw=self.raw,None
        if raw is None:
            return
        try:
            raw.rollback()
            self.raw=raw
            self.unlock()
            self.raw=None
            if self.cfg.get('preview') or self.cfg.get('ephemeral'):
                raw.close()
            else:
                with GUARD:
                    limit=2 if self.cfg['user']=='callharu_runner' else 12
                    if sum(map(len,POOL.values()))>=limit:
                        oldest=next(group for group in POOL.values() if group)
                        oldest.pop(0)[0].close()
                    POOL[self.key].append((raw,time.monotonic()))
        except Exception:
            self.raw=None
            try:
                raw.close()
            except Exception:
                pass

        if self.cfg.get('ephemeral'):
            sandbox.release(self.cfg['database'])
        if self.cfg.get('ephemeral') or self.cfg.get('preview'):
            with GUARD:
                if not POOL.get(self.key):
                    POOL.pop(self.key,None)
                NAMES.pop((self.key,self.prefix),None)
                READY.difference_update([mark for mark in READY if mark[:2]==(self.key,self.prefix)])

    def __enter__(self):
        return self

    def __exit__(self,kind,*_):
        self.rollback() if kind else self.commit()
