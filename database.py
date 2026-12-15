"""Create one small, lazy pool per worker. Maintenance commands use separate roles."""
import os
from threading import Lock
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_pool=None
_lock=Lock()

def db():
    global _pool
    size=int(os.getenv('DB_POOL_SIZE','2'))
    kwargs=dict(row_factory=dict_row,connect_timeout=5)
    if not size:return psycopg.connect(**kwargs)
    with _lock:
        if _pool is None:
            _pool=ConnectionPool(kwargs=kwargs,min_size=0,max_size=size,timeout=6,
                                 max_idle=120,open=True,check=ConnectionPool.check_connection)
    return _pool.connection()
