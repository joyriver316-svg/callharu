"""The one door to the database.

The application is written against sqlite3. When CG_DB_HOST is set (environment, or a .env
file next to this module) the files under data/ live in that MariaDB database instead, and
this module turns the SQLite statements into MariaDB ones. Tests and any path outside data/
keep using SQLite files.
"""
import hashlib
import os
import re
import sqlite3
import sys
import threading
import time
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"
KEYS=("CG_DB_HOST","CG_DB_PORT","CG_DB_NAME","CG_DB_USER","CG_DB_PASSWORD")
WRITER="answerly-writer"   # one writer at a time, as with SQLite's BEGIN IMMEDIATE
IDLE=60                    # seconds a pooled connection is trusted without a ping

def settings():
    env={k:os.environ[k] for k in KEYS if os.environ.get(k)}
    file=ROOT/".env"
    if "CG_DB_HOST" not in env and file.exists():
        for line in file.read_text(encoding="utf-8").splitlines():
            key,_,value=line.strip().partition("=")
            if key in KEYS and value:
                env.setdefault(key,value)
    if not env.get("CG_DB_HOST"):
        return None
    return dict(host=env["CG_DB_HOST"],port=int(env.get("CG_DB_PORT",3306)),database=env.get("CG_DB_NAME","answerly"),
                user=env.get("CG_DB_USER","answerly"),password=env.get("CG_DB_PASSWORD",""))

def testing():
    main=getattr(sys.modules.get("__main__"),"__file__",None) or (sys.argv[0] if sys.argv else "")
    path=Path(main)
    return "pytest" in sys.modules or path.name.startswith("test_") or path.parent.name=="unittest"

def target(path):
    """Connection settings for this file's tables, or None when it stays a SQLite file."""
    path=Path(path)
    scratch=os.environ.get("CG_DB_TEST_HOST")   # run the test suite against a throwaway MariaDB
    if scratch:
        host,_,port=scratch.partition(":")
        return dict(host=host,port=int(port or 3306),user="root",password=os.environ.get("CG_DB_TEST_PASSWORD",""),
                    database="t_"+hashlib.md5(str(path).encode()).hexdigest()[:16],create=True)
    if testing() or path.parent.resolve()!=DATA.resolve():
        return None
    return settings()

def connect(path,timeout=10):
    cfg=target(path)
    if cfg:
        return Maria(cfg,timeout)
    Path(path).parent.mkdir(exist_ok=True)
    return sqlite3.connect(path,timeout=timeout)

def shared():
    """True when the data lives on the database server rather than in this machine's files."""
    return bool(target(DATA/"policy_center.sqlite"))

# ---- SQLite statements as MariaDB statements ----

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
TABLE=re.compile(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)\s*\((.*)\)\s*$",re.I|re.S)
INDEX=re.compile(r"CREATE\s+(UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+(\w+)\s+ON\s+(\w+)\s*\(([^)]*)\)\s*(?:WHERE\s+(.*))?$",re.I|re.S)
TRIGGER=re.compile(r"CREATE\s+TRIGGER\s+IF\s+NOT\s+EXISTS\s+(\w+)\s+AFTER\s+UPDATE\s+OF\s+([\w,\s]+?)\s+ON\s+(\w+)\s+BEGIN\s+(.*?);?\s*END\s*$",re.I|re.S)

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

def schema(script):
    """MariaDB statements that create what this SQLite schema script creates."""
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
            same=" AND ".join(f"NEW.{c}<=>OLD.{c}" for c in names(trigger[2]))
            out.append(f"CREATE TRIGGER IF NOT EXISTS {trigger[1]} AFTER UPDATE ON {trigger[3]} FOR EACH ROW "
                       f"BEGIN IF NOT ({same}) THEN {trigger[4]}; END IF; END")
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
        rest=functions(rest[0]) if rest else ""
        inline=bool(re.search(r"\b(PRIMARY\s+KEY|UNIQUE)\b",rest,re.I))
        if kind.upper()=="TEXT":
            kind="VARCHAR(190)" if inline or column.lower() in keyed else "LONGTEXT"
        elif kind.upper()=="INTEGER" and re.search(r"\bPRIMARY\s+KEY\b",rest,re.I):
            kind,numbered="BIGINT",column
            # A key that points at another table's row (PRIMARY KEY REFERENCES t(id)): SQLite does
            # not enforce the reference here, and MariaDB accepts nothing after it.
            rest=re.sub(r"\s*\bREFERENCES\s+\w+\s*\([^)]*\)(?:\s+ON\s+(?:DELETE|UPDATE)\s+(?:CASCADE|RESTRICT|SET\s+NULL|NO\s+ACTION))*","",rest,flags=re.I)
            rest=re.sub(r"\s*\bAUTOINCREMENT\b","",rest,flags=re.I)+" AUTO_INCREMENT"
        else:
            kind=TYPES.get(kind.upper(),kind)
        rest=re.sub(r"\bCOLLATE\s+NOCASE\b","COLLATE utf8mb4_general_ci",rest,flags=re.I)
        lines.append(f"`{column}` {kind} {rest}".rstrip())
    # SQLite's implicit rowid, for ORDER BY rowid: the integer key itself, or a hidden counter.
    if numbered:
        lines.append(f"rowid BIGINT AS (`{numbered}`) VIRTUAL INVISIBLE")
    else:
        lines+=["rowid BIGINT NOT NULL AUTO_INCREMENT INVISIBLE","UNIQUE KEY rowid(rowid)"]
    return f"CREATE TABLE IF NOT EXISTS {name}({','.join(lines)}) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin"

# ---- a sqlite3-shaped connection over PyMySQL ----

class Row(tuple):
    """A result row: a tuple that also answers to column names, like sqlite3.Row."""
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
GUARD=threading.Lock()

def failure(error):
    import pymysql
    kind=sqlite3.IntegrityError if isinstance(error,pymysql.err.IntegrityError) else sqlite3.OperationalError
    return kind(str(error.args[-1] if error.args else error))

class Maria:
    row_factory=None   # rows always answer to both positions and names

    def __init__(self,cfg,timeout=10):
        import pymysql
        self.errors=pymysql.MySQLError
        self.cfg,self.timeout,self.locked,self.raw=cfg,int(timeout),False,None
        self.key=(cfg["host"],cfg["port"],cfg["user"],cfg["database"])
        with GUARD:
            idle=POOL.setdefault(self.key,[])
            while idle and self.raw is None:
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
                     client_flag=pymysql.constants.CLIENT.FOUND_ROWS,
                     init_command="SET SESSION time_zone='+09:00',sql_mode=CONCAT(@@sql_mode,',PIPES_AS_CONCAT,NO_AUTO_VALUE_ON_ZERO')")
        try:
            if cfg.get("create"):
                with pymysql.connect(**options) as admin:
                    admin.cursor().execute(f"CREATE DATABASE IF NOT EXISTS `{cfg['database']}` CHARACTER SET utf8mb4 COLLATE utf8mb4_bin")
            return pymysql.connect(database=cfg["database"],**options)
        except self.errors as error:
            raise failure(error) from None

    def run(self,sql,args=(),many=False):
        cursor=self.raw.cursor()
        try:
            (cursor.executemany if many else cursor.execute)(sql,list(args) if many else args if isinstance(args,dict) else tuple(args))
        except self.errors as error:
            raise failure(error) from None
        return Result(cursor)

    def execute(self,sql,args=()):
        head=sql.strip().upper()
        if head.startswith("BEGIN"):
            if "IMMEDIATE" in head and not self.locked:
                if self.run("SELECT GET_LOCK(%s,%s)",(WRITER+":"+self.cfg["database"],self.timeout)).fetchone()[0]!=1:
                    raise sqlite3.OperationalError("database is locked")
                self.locked=True
            return self.run("START TRANSACTION")
        if head.startswith("CREATE "):
            self.executescript(sql)
            return self.run("DO 0")
        return self.run(translate(sql),args)

    def executemany(self,sql,rows):
        rows=list(rows)
        return self.run(translate(sql),rows,True) if rows else self.run("DO 0")

    def executescript(self,script):
        mark=(self.key,hashlib.sha256(script.encode()).hexdigest())
        if mark in READY:
            return
        for statement in schema(script):
            try:
                self.run(statement.replace("%","%%"))
            except sqlite3.OperationalError:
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
            self.run("SELECT RELEASE_LOCK(%s)",(WRITER+":"+self.cfg["database"],))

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
            with GUARD:
                POOL[self.key].append((raw,time.monotonic()))
        except Exception:
            self.raw=None
            try:
                raw.close()
            except Exception:
                pass

    def __enter__(self):
        return self

    def __exit__(self,kind,*_):
        self.rollback() if kind else self.commit()
