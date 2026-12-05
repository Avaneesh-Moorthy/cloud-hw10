"""
dbq.py - print HW10 database tables / query results as text tables.

  python3 dbq.py --sql-instance P:R:I --tables          # row counts + every row of both tables
  python3 dbq.py --sql-instance P:R:I "SELECT ..."      # any query
Runs on a web-server VM (its service account can reach Cloud SQL and the password secret).
"""
import argparse

import sqlalchemy

import db


def show(conn, sql):
    res = conn.execute(sqlalchemy.text(sql))
    cols = list(res.keys())
    rows = [[("" if v is None else str(v)) for v in r] for r in res]
    w = [max([len(c)] + [len(r[i]) for r in rows]) for i, c in enumerate(cols)]
    line = "+" + "+".join("-" * (x + 2) for x in w) + "+"
    print(f"mysql> {' '.join(sql.split())};")
    print(line)
    print("| " + " | ".join(c.ljust(w[i]) for i, c in enumerate(cols)) + " |")
    print(line)
    for r in rows:
        print("| " + " | ".join(v.ljust(w[i]) for i, v in enumerate(r)) + " |")
    print(line)
    print(f"{len(rows)} row(s)\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="cedar-pottery-508921-u1")
    ap.add_argument("--sql-instance", required=True)
    ap.add_argument("--db-name", default="hw10")
    ap.add_argument("--db-user", default="hw10app")
    ap.add_argument("--db-secret", default="hw10-db-password")
    ap.add_argument("--tables", action="store_true")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("sql", nargs="*")
    a = ap.parse_args()
    engine = db.make_engine(a.sql_instance, a.db_user, db.get_password(a.project, a.db_secret),
                            a.db_name, pool_size=1)
    q = list(a.sql)
    if a.tables:
        q += ["SELECT (SELECT COUNT(*) FROM requests) AS requests_rows, "
              "(SELECT COUNT(*) FROM failed_requests) AS failed_requests_rows",
              "SELECT request_id, received_at, method, country, client_ip, gender, age_group AS age, "
              "income_group AS income, is_banned, client_time AS time, requested_file, status_code, "
              f"served_by FROM requests ORDER BY request_id LIMIT {a.limit}",
              f"SELECT * FROM failed_requests ORDER BY failure_id LIMIT {a.limit}"]
    with engine.connect() as conn:
        for s in q:
            show(conn, s)


if __name__ == "__main__":
    main()
