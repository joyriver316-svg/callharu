"""The one door to the database.

The application is written against sqlite3. The files under data/ live in one MariaDB
database, on SERVER, wherever the program is started: on the server itself or on a developer's
PC. This module turns the SQLite statements into MariaDB ones. CG_DB_* (environment, or the
.env file of the repository) say how to reach it; only the password has no default. Tests and
any path outside data/ keep using SQLite files.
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

ROOT=Path(__file__).resolve().parents[1]   # the repository: data/ and .env
DATA=ROOT/"data"
KEYS=("CG_DB_HOST","CG_DB_PORT","CG_DB_NAME","CG_DB_USER","CG_DB_PASSWORD")
SERVER="175.126.146.186"   # the one MariaDB. On the server CG_DB_HOST names the same one from inside (compose.yaml)
WRITER="answerly-writer"   # one writer at a time, as with SQLite's BEGIN IMMEDIATE
IDLE=60                    # seconds a pooled connection is trusted without a ping
# Files whose tables share names with another file's: in the one database each gets a prefix.
PREFIXES={"policy_center.sqlite":"admin_","answerly-beta.sqlite":"portal_"}
ADOPTS="admin_"   # tables created before prefixes existed carry none: they become this file's

def settings():
    env={k:os.environ[k] for k in KEYS if os.environ.get(k)}
    file=ROOT/".env"
    if file.exists():   # the environment wins over the file
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            key,_,value=line.strip().partition("=")
            if key.strip() in KEYS and value.strip():
                env.setdefault(key.strip(),value.strip())
    return dict(host=env.get("CG_DB_HOST",SERVER),port=int(env.get("CG_DB_PORT",3306)),database=env.get("CG_DB_NAME","answerly"),
                user=env.get("CG_DB_USER","answerly"),password=env.get("CG_DB_PASSWORD",""))

def testing():
    main=getattr(sys.modules.get("__main__"),"__file__",None) or (sys.argv[0] if sys.argv else "")
    path=Path(main)
    return "pytest" in sys.modules or path.name.startswith("test_") or path.parent.name=="unittest"

local_binding = None  # set only by the isolated local launcher

def target(path):
    """Connection settings for this file's tables, or None when it stays a SQLite file."""
    path=Path(path)
    if local_binding:
        directory,cfg=local_binding
        if path.parent.resolve()==directory and path.name in PREFIXES:
            return dict(cfg,prefix=PREFIXES[path.name])
        if path.parent.resolve()==DATA.resolve():
            raise RuntimeError('Server storage blocked by local development mode')
        return None
    scratch=os.environ.get("CG_DB_TEST_HOST")   # run the test suite against a throwaway MariaDB
    if scratch:
        host,_,port=scratch.partition(":")
        return dict(host=host,port=int(port or 3306),user="root",password=os.environ.get("CG_DB_TEST_PASSWORD",""),
                    database="t_"+hashlib.md5(str(path).encode()).hexdigest()[:16],create=True,
                    prefix=PREFIXES.get(path.name,""))
    if testing() or path.parent.resolve()!=DATA.resolve():
        return None
    cfg=settings()
    return cfg and dict(cfg,prefix=PREFIXES.get(path.name,""))

def connect(path,timeout=10):
    cfg=target(path)
    if cfg:
        return Maria(cfg,timeout)
    Path(path).parent.mkdir(exist_ok=True)
    return sqlite3.connect(path,timeout=timeout)

def shared():
    """True when the data lives on the database server rather than in this machine's files."""
    return bool(local_binding) or bool(target(DATA/"policy_center.sqlite"))

def present(path):
    """True when there is something to read: the database server, or the file itself."""
    return bool(target(path)) or Path(path).exists()

def reader(path,timeout=10):
    """The same tables another part of the application writes, opened only to read them."""
    cfg=target(path)
    if cfg:
        return Maria(cfg,timeout)
    return sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=timeout)

def has(db,table):
    if isinstance(db,Maria):
        return bool(db.run("SELECT 1 FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name=%s",(db.prefix+table,)).fetchone())
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name=?",(table,)).fetchone())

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
    (r"\bAS\s+TEXT\s*\)","AS CHAR)"),   # CAST(x AS TEXT)
    (r"\bCOLLATE\s+BINARY\b","COLLATE utf8mb4_bin"),
    (r"\bCOLLATE\s+NOCASE\b","COLLATE utf8mb4_general_ci"),
    (r"\brandomblob\(","RANDOM_BYTES("),
    # JSON true is the text 'true' here, where SQLite hands back 1.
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
TABLE=re.compile(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+(\w+)\s*\((.*)\)\s*$",re.I|re.S)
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
            # A key that points at another table's row (PRIMARY KEY REFERENCES t(id)): SQLite does
            # not enforce the reference here, and MariaDB accepts nothing after it.
            rest=re.sub(r"\s*\bREFERENCES\s+\w+\s*\([^)]*\)(?:\s+ON\s+(?:DELETE|UPDATE)\s+(?:CASCADE|RESTRICT|SET\s+NULL|NO\s+ACTION))*","",rest,flags=re.I)
            rest=re.sub(r"\s*\bAUTOINCREMENT\b","",rest,flags=re.I)
            if not re.search(r"\bCHECK\s*\(",rest,re.I):   # a checked key is given its value, never numbered
                rest+=" AUTO_INCREMENT"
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
NAMES={}         # (database, prefix) -> the prefixed tables' names in the application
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
        self.prefix=cfg.get("prefix","")
        self.lock=WRITER+":"+cfg["database"]+":"+self.prefix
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
                if self.run("SELECT GET_LOCK(%s,%s)",(self.lock,self.timeout)).fetchone()[0]!=1:
                    raise sqlite3.OperationalError("database is locked")
                self.locked=True
            return self.run("START TRANSACTION")
        if head.startswith("CREATE "):
            self.executescript(sql)
            return self.run("DO 0")
        found=re.match(r"PRAGMA\s+table_info\(\s*(\w+)\s*\)\s*;?\s*$",sql.strip(),re.I)
        if found:
            return self.run("SELECT ordinal_position-1,column_name,column_type FROM information_schema.columns WHERE table_schema=DATABASE() "
                            "AND table_name=%s AND column_name!='rowid' AND column_name NOT LIKE %s ORDER BY ordinal_position",(self.prefix+found[1],"%\\_on"))
        return self.run(self.statement(sql),args)

    def executemany(self,sql,rows):
        rows=list(rows)
        return self.run(self.statement(sql),rows,True) if rows else self.run("DO 0")

    def named(self):
        """The tables that carry this connection's prefix, by their names in the application."""
        if not self.prefix:
            return frozenset()
        mark=(self.key,self.prefix)
        self.adopt()
        if mark not in NAMES:
            NAMES[mark]=frozenset(row[0][len(self.prefix):].lower() for row in self.run(
                "SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE() AND LEFT(table_name,%s)=%s",
                (len(self.prefix),self.prefix)).fetchall())
        return NAMES[mark]

    def statement(self,sql):
        return translate(rename(sql,self.prefix,self.named()) if self.prefix else sql)

    def adopt(self):
        """Give the tables from before prefixes their prefix, once, all in one statement."""
        mark=(self.key,"adopted")
        if self.prefix!=ADOPTS or mark in READY:
            return
        known=tuple(PREFIXES.values())
        def bare(kind):
            rows=self.run(f"SELECT {kind}_name FROM information_schema.{kind}s WHERE {kind}_schema=DATABASE()").fetchall()
            return [row[0] for row in rows if not row[0].startswith(known)]
        taken=self.run("SELECT 1 FROM information_schema.tables WHERE table_schema=DATABASE() AND LEFT(table_name,%s)=%s LIMIT 1",
                       (len(self.prefix),self.prefix)).fetchone()
        if not taken and bare("table"):   # only ever once: later bare tables belong to files without a prefix
            if self.run("SELECT GET_LOCK(%s,%s)",(WRITER+":adopt",120)).fetchone()[0]!=1:
                raise sqlite3.OperationalError("database is locked")
            try:
                tables=bare("table")   # another process may have finished meanwhile
                if tables:
                    # Their triggers name tables as they were: the schema script writes them again.
                    for name in bare("trigger"):
                        self.run(f"DROP TRIGGER IF EXISTS `{name}`")
                    self.run("RENAME TABLE "+",".join(f"`{name}` TO `{self.prefix}{name}`" for name in tables))
                    NAMES.pop((self.key,self.prefix),None)
            finally:
                self.run("SELECT RELEASE_LOCK(%s)",(WRITER+":adopt",))
        READY.add(mark)

    def executescript(self,script):
        mark=(self.key,self.prefix,hashlib.sha256(script.encode()).hexdigest())
        if mark in READY:
            return
        self.adopt()
        if self.prefix:
            NAMES[(self.key,self.prefix)]=self.named()|tables(script)
            script=rename(script,self.prefix,self.named())
        for statement in schema(script,self.prefix):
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
