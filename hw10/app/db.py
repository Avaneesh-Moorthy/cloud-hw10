"""
db.py - Cloud SQL helpers for HW10 (web server and dbq.py).

* Connects with the Cloud SQL Python Connector (IAM-authorised, TLS, no IP allow-list).
  The password comes from Secret Manager (or the DB_PASS environment variable).
* init_schema() creates MISSING tables only. It never drops or alters anything, so
  existing rows are kept. It is safe when both web servers start at the same moment:
  the whole check-and-create runs while holding a MySQL named lock (GET_LOCK), so
  only one server creates the tables and the other waits, then sees they exist.
  CREATE TABLE IF NOT EXISTS is a second line of defence.
"""

import os
import time

import sqlalchemy

SCHEMA_LOCK = "hw10_schema_init"

# table name -> CREATE statement (HW5 schema + method and served_by)
TABLES = {
    # every application request (health probes are not recorded)
    "requests": """
    CREATE TABLE IF NOT EXISTS requests (
        request_id      BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
        received_at     DATETIME(6)     NOT NULL,           -- server time (UTC)
        method          VARCHAR(10)     NOT NULL,
        country         VARCHAR(64)     NULL,                -- X-country
        client_ip       VARCHAR(45)     NULL,                -- X-client-IP
        gender          VARCHAR(16)     NULL,                -- X-gender
        age_group       VARCHAR(16)     NULL,                -- X-age
        income_group    VARCHAR(16)     NULL,                -- X-income
        is_banned       BOOLEAN         NOT NULL DEFAULT FALSE,
        client_time     DATETIME        NULL,                -- X-time as sent by the client
        time_of_day     TINYINT UNSIGNED NULL,               -- hour 0-23 from X-time
        requested_file  VARCHAR(255)    NOT NULL,
        status_code     SMALLINT UNSIGNED NOT NULL,
        served_by       VARCHAR(64)     NOT NULL,            -- web-server VM that answered
        PRIMARY KEY (request_id),
        INDEX idx_status (status_code)
    ) ENGINE=InnoDB""",
    # non-200 requests only
    "failed_requests": """
    CREATE TABLE IF NOT EXISTS failed_requests (
        failure_id      BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
        request_time    DATETIME(6)     NOT NULL,
        method          VARCHAR(10)     NOT NULL,
        requested_file  VARCHAR(255)    NOT NULL,
        country         VARCHAR(64)     NULL,
        error_code      SMALLINT UNSIGNED NOT NULL,
        served_by       VARCHAR(64)     NOT NULL,
        PRIMARY KEY (failure_id),
        INDEX idx_error (error_code)
    ) ENGINE=InnoDB""",
}


def get_password(project, secret):
    if os.environ.get("DB_PASS"):
        return os.environ["DB_PASS"]
    from google.cloud import secretmanager
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project}/secrets/{secret}/versions/latest"
    return client.access_secret_version(name=name).payload.data.decode().strip()


def make_engine(instance_connection_name, user, password, db, pool_size=5):
    """SQLAlchemy connection pool on top of the Cloud SQL Python Connector."""
    from google.cloud.sql.connector import Connector
    connector = Connector()

    def getconn():
        return connector.connect(instance_connection_name, "pymysql",
                                 user=user, password=password, db=db)

    return sqlalchemy.create_engine("mysql+pymysql://", creator=getconn,
                                    pool_size=pool_size, max_overflow=5,
                                    pool_pre_ping=True, pool_recycle=1800)


def init_schema(engine, who="?", lock_timeout=120):
    """Create missing tables under a named lock. Returns a dict describing what happened."""
    t0 = time.monotonic()
    with engine.connect() as conn:
        got = conn.execute(sqlalchemy.text("SELECT GET_LOCK(:n, :t)"),
                           {"n": SCHEMA_LOCK, "t": lock_timeout}).scalar()
        if got != 1:
            raise RuntimeError(f"could not get schema lock {SCHEMA_LOCK} in {lock_timeout}s")
        waited = time.monotonic() - t0
        try:
            existing = {r[0].lower() for r in conn.execute(sqlalchemy.text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = DATABASE()"))}
            created = []
            for name, ddl in TABLES.items():
                if name not in existing:
                    conn.execute(sqlalchemy.text(ddl))
                    created.append(name)
            conn.commit()
            counts = {n: conn.execute(sqlalchemy.text(f"SELECT COUNT(*) FROM {n}")).scalar()
                      for n in TABLES}
        finally:
            conn.execute(sqlalchemy.text("SELECT RELEASE_LOCK(:n)"), {"n": SCHEMA_LOCK})
            conn.commit()
    return {"who": who, "lock_wait_s": round(waited, 3), "created": created,
            "already_present": sorted(set(TABLES) - set(created)), "rows": counts}


def connect_with_retry(make, init, attempts=60, delay=10):
    """Cloud SQL, IAM grants and the secret can take a few minutes after `terraform apply`:
    keep trying instead of crashing."""
    last = None
    for i in range(1, attempts + 1):
        try:
            engine = make()
            return engine, init(engine)
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"database not ready (attempt {i}/{attempts}): {e!r:.200}", flush=True)
            time.sleep(delay)
    raise RuntimeError(f"database still not reachable: {last!r}")
