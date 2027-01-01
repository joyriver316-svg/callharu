"""Disposable schemas on the development MariaDB. No access to application schemas."""
import atexit
from contextlib import closing
from pathlib import Path
import os
import re
import secrets
import socket
import subprocess
import threading

import pymysql

ROOT = Path(__file__).resolve().parents[2]
_lock = threading.RLock()
_schemas = {}
_tunnel = None
_settings = None
_process = os.getpid()


def _connection_settings():
    global _settings, _tunnel
    if os.getpid() != _process:
        raise RuntimeError('Start a fresh process for database tests')
    if _settings is not None:
        return _settings
    secret = Path('/run/secrets/callharu-test-maria')
    if secret.is_file():
        host, port = 'callharu-dev-mariadb', 3306
        password = secret.read_text('ascii').strip()
    else:
        # The remote command holds the forwarding socket until stdin closes.
        from scripts.start.local.dev_maria import SSH, SERVER
        host = '127.0.0.1'
        with closing(socket.socket()) as sock:
            sock.bind((host,0))
            port = sock.getsockname()[1]
        command = [*SSH,'-o','ExitOnForwardFailure=yes','-L',f'{host}:{port}:127.0.0.1:33317',
                   SERVER,'cat "$HOME/callharu-dev/secrets/test-maria-password" && echo && cat >/dev/null']
        _tunnel = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        password = _tunnel.stdout.readline(128).decode('ascii').strip()
    if not re.fullmatch('[a-f0-9]{64}',password):
        raise RuntimeError('Development MariaDB test access unavailable. Check the SSH connection.')
    cfg = dict(host=host, port=port, user='callharu_runner', password=password)
    with pymysql.connect(**cfg, connect_timeout=6,read_timeout=10) as raw, raw.cursor() as cur:
        cur.execute('SELECT SUBSTRING_INDEX(CURRENT_USER(),%s,1),VERSION()',('@',))
        user,version=cur.fetchone()
        if user != 'callharu_runner' or 'MariaDB' not in version:
            raise RuntimeError('Expected the development test account on MariaDB')
    _settings = cfg
    return cfg


def exists(key):
    return key in _schemas


def quality_connection():
    """Open a connection to this test process's private quality schema."""
    with _lock:
        key = 'quality'
        new = not exists(key)
        cfg = allocate(key)
        try:
            if new:
                with pymysql.connect(**cfg, charset='utf8mb4', autocommit=True) as raw, raw.cursor() as cur:
                    for sql in (ROOT/'quality/schema.sql').read_text('utf8').split(';'):
                        if sql.strip():
                            cur.execute(sql)
            return pymysql.connect(**cfg, charset='utf8mb4', binary_prefix=True, autocommit=False,
                                   init_command="SET time_zone='+00:00', innodb_lock_wait_timeout=5",
                                   conv={**pymysql.converters.conversions,
                                         pymysql.constants.FIELD_TYPE.DATETIME: str})
        except Exception:
            if new:
                release(cfg['database'])
            raise


def allocate(key=None):
    """A stable key shares one database for the lifetime of the test process."""
    with _lock:
        cfg = _connection_settings()
        if key is None:
            key = object()
        if key not in _schemas:
            name = 'chqa_' + secrets.token_hex(12)
            with pymysql.connect(**cfg,connect_timeout=5) as raw, raw.cursor() as cur:
                cur.execute(f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_bin')
            _schemas[key] = name
        return dict(cfg, database=_schemas[key])


def release(name):
    with _lock:
        if not re.fullmatch('chqa_[a-f0-9]{24}',name) or name not in _schemas.values():
            raise ValueError('Not a schema created by this test process')
        key = next(k for k,v in _schemas.items() if v==name)
        with pymysql.connect(**_connection_settings(),connect_timeout=5) as raw, raw.cursor() as cur:
            cur.execute(f'DROP DATABASE `{name}`')
        del _schemas[key]


@atexit.register
def shutdown():
    if os.getpid()!=_process:
        return
    try:
        if _settings and _schemas:
            with pymysql.connect(**_settings, connect_timeout=5) as raw, raw.cursor() as cur:
                for name in list(_schemas.values()):
                    if re.fullmatch('chqa_[a-f0-9]{24}',name):
                        cur.execute(f'DROP DATABASE IF EXISTS `{name}`')
                _schemas.clear()
    finally:
        if _tunnel is not None:
            _tunnel.stdin.close()
            _tunnel.stdout.close()
            try:
                _tunnel.wait(timeout=5)
            except subprocess.TimeoutExpired:
                _tunnel.terminate()
                _tunnel.wait(timeout=5)
