"""Isolated MySQL connection helper with connection pooling."""

import os
import time
from dotenv import load_dotenv

load_dotenv()

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_SSL_CA_PATH = os.path.join(_BASE_DIR, "global-bundle.pem")

DB_CONFIG = {
    "host": os.getenv("CRICKET_DB_HOST"),
    "port": int(os.getenv("CRICKET_DB_PORT", "3306")),
    "user": os.getenv("CRICKET_DB_USER"),
    "password": os.getenv("CRICKET_DB_PASSWORD"),
    "database": os.getenv("CRICKET_DB_NAME", "CricketTournament"),
    "connection_timeout": int(os.getenv("CRICKET_DB_TIMEOUT", "10")),
    "read_timeout": int(os.getenv("CRICKET_DB_READ_TIMEOUT", "30")),
    "write_timeout": int(os.getenv("CRICKET_DB_WRITE_TIMEOUT", "30")),
}


_ssl_mode = (os.getenv("CRICKET_DB_SSL", "") or "").strip().lower()
_db_host = (DB_CONFIG.get("host") or "").strip().lower()
_use_rds_ssl = (
    os.path.exists(_SSL_CA_PATH)
    and _ssl_mode not in ("0", "false", "no", "off", "disable")
    and (_ssl_mode in ("1", "true", "yes", "on", "require") or _db_host not in ("", "localhost", "127.0.0.1"))
)
if _use_rds_ssl:
    DB_CONFIG["ssl_ca"] = _SSL_CA_PATH
    DB_CONFIG["ssl_verify_cert"] = True

_POOL_CONFIG = {
    **DB_CONFIG,
    "pool_name": "cricket_rds_pool",
    "pool_size": 5,
    "pool_reset_session": False,
}

_LAST_CONNECT_ERR_TS = 0.0
_LAST_CONNECT_ERR_MSG = ""
_OFFLINE_BACKOFF_SEC = 3.0


def get_connection(bypass_backoff=False):
    """Return a pooled MySQL connection to the existing database."""
    global _LAST_CONNECT_ERR_TS, _LAST_CONNECT_ERR_MSG
    try:
        import mysql.connector
    except ImportError as exc:
        raise RuntimeError(
            "mysql-connector-python is not installed. "
            "Install it with: pip install mysql-connector-python"
        ) from exc

    if not (DB_CONFIG.get("host") or "").strip():
        raise ConnectionError("CRICKET_DB_HOST is not configured in .env or environment variables.")

    now = time.monotonic()
    if not bypass_backoff and _LAST_CONNECT_ERR_TS and (now - _LAST_CONNECT_ERR_TS) < _OFFLINE_BACKOFF_SEC:
        raise ConnectionError(_LAST_CONNECT_ERR_MSG or "MySQL server is currently unreachable.")

    try:
        conn = mysql.connector.connect(**_POOL_CONFIG)
        _LAST_CONNECT_ERR_TS = 0.0
        _LAST_CONNECT_ERR_MSG = ""
        return conn
    except Exception as exc:
        _LAST_CONNECT_ERR_TS = time.monotonic()
        _LAST_CONNECT_ERR_MSG = str(exc)
        raise


def check_connection():
    """Verify connectivity to the configured MySQL database."""
    conn = None
    try:
        conn = get_connection(bypass_backoff=True)
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
        cursor.close()
        return True, "Connected to {}@{}".format(
            DB_CONFIG["database"], DB_CONFIG["host"]
        )
    except Exception as exc:
        return False, str(exc)
    finally:
        if conn is not None:
            try:
                conn.close()  # Returns connection back to the pool
            except Exception:
                pass