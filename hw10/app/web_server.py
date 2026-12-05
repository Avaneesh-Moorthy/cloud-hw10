"""
HW10 web server - HW4 behaviour + HW5 database logging + HW8 load-balancer support.
Two copies run on VMs hw10-web-a / hw10-web-b (different zones) behind a Network LB.

  GET  /<file>                 -> 200 + file from the HW2 bucket   (file in the URL path)
  POST /  {"filename": ...}    -> 200 + file                         (file in the payload)
  missing file                 -> 404   Cloud Logging WARNING
  PUT DELETE HEAD CONNECT OPTIONS TRACE PATCH (any other method)
                               -> 501   Cloud Logging ERROR
  X-country export-banned      -> 400   Cloud Logging CRITICAL + Pub/Sub -> listener VM
  GET /healthz                 -> 200   load-balancer health check (NOT logged, NOT in the DB)

Every application request is inserted into table `requests` (country, client IP, gender,
age, income, is_banned, time, requested file, status, served_by); every non-200 request
is also inserted into `failed_requests`. Each response carries X-Zone and X-Instance so
the client can see which backend answered (HW8).

The HTTP port is opened only after the database is reachable and the tables exist, so the
health check (and therefore the load balancer) only sends traffic to a ready server.
"""

import argparse
import datetime
import html
import json
import logging
import signal
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote

import sqlalchemy

import db

FORBIDDEN = {"north korea", "iran", "cuba", "myanmar", "iraq",
             "libya", "sudan", "zimbabwe", "syria"}
LOG_NAME = "hw10-web-server"
CFG = {"bucket": "", "prefix": "pages/", "topic": "", "zone": "local", "instance": "local"}
STATE = {"bucket": None, "publisher": None, "log": None, "engine": None}


# ------------------------------------------------------------------ helpers
def metadata(path, default):
    """Ask the GCE metadata server (zone / instance name); default when not on GCE."""
    try:
        req = urllib.request.Request("http://metadata.google.internal/computeMetadata/v1/" + path,
                                     headers={"Metadata-Flavor": "Google"})
        return urllib.request.urlopen(req, timeout=2).read().decode()
    except OSError:
        return default


def setup_logging(use_cloud):
    log = logging.getLogger(LOG_NAME)
    log.setLevel(logging.INFO)
    log.propagate = False
    if use_cloud:
        import google.cloud.logging
        from google.cloud.logging.handlers import CloudLoggingHandler
        log.addHandler(CloudLoggingHandler(google.cloud.logging.Client(), name=LOG_NAME))
    else:
        class J(logging.Formatter):
            def format(self, r):
                return json.dumps({"severity": r.levelname, "message": r.getMessage(),
                                   **getattr(r, "json_fields", {})})
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(J())
        log.addHandler(h)
    return log


def log_event(severity, info, status, reason):
    fields = {"status": status, "reason": reason, "method": info["method"], "path": info["path"],
              "file": info["file"], "country": info["country"], "client_ip": info["client_ip"],
              "served_by": CFG["instance"], "zone": CFG["zone"]}
    print(f"{severity} {status}: {reason} | method={info['method']} path={info['path']}", flush=True)
    STATE["log"].log(getattr(logging, severity), f"{status} {reason}",
                     extra={"json_fields": fields,
                            "http_request": {"requestMethod": info["method"],
                                             "requestUrl": info["path"], "status": status}})


def _client_time(value):
    """X-time looks like '2026-12-05 18:00:00' -> (datetime | None, hour | None)."""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%H:%M:%S"):
        try:
            dt = datetime.datetime.strptime((value or "").strip(), fmt)
            return (dt if dt.year > 1900 else None), dt.hour
        except ValueError:
            pass
    return None, None


def _clean(v, n):
    v = (v or "").strip()
    return v[:n] if v else None


def request_info(req, body_name=None):
    if req.command == "POST":
        name = body_name or ""
    else:
        name = req.path.split("?")[0]
    name = unquote(name).lstrip("/")
    h = req.headers
    country = _clean(h.get("X-country"), 64)
    ctime, hour = _client_time(h.get("X-time"))
    return {"received_at": datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
            "method": req.command[:10], "path": req.path, "file": name[:255],
            "country": country,
            "client_ip": _clean(h.get("X-client-IP"), 45) or req.client_address[0],
            "gender": _clean(h.get("X-gender"), 16), "age_group": _clean(h.get("X-age"), 16),
            "income_group": _clean(h.get("X-income"), 16),
            "is_banned": bool(country and country.lower() in FORBIDDEN),
            "client_time": ctime, "time_of_day": hour, "served_by": CFG["instance"]}


def read_from_storage(name):
    """File bytes from the bucket, or None. Accepts 'pages/12.html', '12.html', 'bucket/pages/12.html'."""
    from google.api_core.exceptions import NotFound
    if name.startswith(CFG["bucket"] + "/"):
        name = name[len(CFG["bucket"]) + 1:]
    candidates = [name] if name.startswith(CFG["prefix"]) else [CFG["prefix"] + name.split("/")[-1], name]
    for obj in candidates:
        if obj and not obj.endswith("/"):
            try:
                return STATE["bucket"].blob(obj).download_as_bytes()
            except NotFound:
                continue
    return None


INSERT_REQUEST = sqlalchemy.text("""
    INSERT INTO requests (received_at, method, country, client_ip, gender, age_group, income_group,
                          is_banned, client_time, time_of_day, requested_file, status_code, served_by)
    VALUES (:received_at, :method, :country, :client_ip, :gender, :age_group, :income_group,
            :is_banned, :client_time, :time_of_day, :file, :status, :served_by)""")
INSERT_FAILED = sqlalchemy.text("""
    INSERT INTO failed_requests (request_time, method, requested_file, country, error_code, served_by)
    VALUES (:received_at, :method, :file, :country, :status, :served_by)""")


def record_in_database(info, status):
    """One transaction: the request row, plus the error row when status != 200."""
    try:
        with STATE["engine"].begin() as conn:
            conn.execute(INSERT_REQUEST, dict(info, status=status))
            if status != 200:
                conn.execute(INSERT_FAILED, dict(info, status=status))
    except Exception as e:  # noqa: BLE001 - a DB problem must not take the web server down
        print("DB insert failed:", repr(e), flush=True)


def publish_forbidden(info):
    if not CFG["topic"] or STATE["publisher"] is None:
        return
    msg = {"time": info["received_at"].isoformat(timespec="seconds") + "+00:00",
           "country": info["country"], "file": info["file"], "method": info["method"],
           "client_ip": info["client_ip"]}
    fut = STATE["publisher"].publish(CFG["topic"], json.dumps(msg).encode(), country=info["country"])
    fut.add_done_callback(lambda f: f.exception() and
                          print("Pub/Sub publish failed:", f.exception(), flush=True))


FORM = b"""<!doctype html><html><body style="font-family:sans-serif">
<h2>HW10 file server (Terraform: 2 VMs + Network LB + Cloud SQL)</h2>
<p>GET: append a file name to the URL, e.g. <code>/pages/123.html</code></p>
<form method="POST"><label>File name (sent with POST):
<input name="filename" value="123.html"></label> <button type="submit">POST</button></form>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "HW10FileServer/1.0"
    protocol_version = "HTTP/1.0"

    def log_message(self, fmt, *args):
        pass

    def __getattr__(self, name):            # do_PUT, do_DELETE, do_HEAD, do_TRACE, ...
        if name.startswith("do_") and name not in ("do_GET", "do_POST"):
            return self.not_implemented
        raise AttributeError(name)

    def send(self, status, body, ctype="text/plain; charset=utf-8"):
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Zone", CFG["zone"])
            self.send_header("X-Instance", CFG["instance"])
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/healthz":               # health probe: no log entry, no DB row
            return self.send(200, f"ok {CFG['instance']} {CFG['zone']}\n".encode())
        if path == "/":
            return self.send(200, FORM, "text/html; charset=utf-8")
        self.file_request(request_info(self))

    def do_POST(self):
        n = min(int(self.headers.get("Content-Length") or 0), 1 << 20)
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        ctype = self.headers.get("Content-Type", "")
        name = ""
        if "json" in ctype:
            try:
                d = json.loads(raw)
                name = str(d.get("filename") or d.get("file") or "")
            except (ValueError, AttributeError):
                pass
        elif "form" in ctype:
            q = parse_qs(raw)
            name = (q.get("filename") or q.get("file") or [""])[0]
        else:
            name = raw.strip()
        self.file_request(request_info(self, name))

    def not_implemented(self):
        info = request_info(self)
        log_event("ERROR", info, 501, "method not implemented")
        self.send(501, b"501 Not Implemented\n")
        record_in_database(info, 501)

    def file_request(self, info):
        if info["is_banned"]:
            publish_forbidden(info)
            log_event("CRITICAL", info, 400, "forbidden country")
            status = 400
            body = f"400 Permission denied: export to {html.escape(info['country'])} is prohibited\n".encode()
            ctype = "text/plain; charset=utf-8"
        else:
            data = read_from_storage(info["file"]) if info["file"] else None
            if data is None:
                log_event("WARNING", info, 404, "file not found")
                status, body = 404, f"404 Not Found: {html.escape(info['file'])}\n".encode()
                ctype = "text/plain; charset=utf-8"
            else:
                status, body, ctype = 200, data, "text/html; charset=utf-8"
        self.send(status, body, ctype)
        record_in_database(info, status)


def setup(a):
    CFG.update(bucket=a.bucket, prefix=a.prefix, topic=a.topic,
               zone=a.zone or metadata("instance/zone", "local").split("/")[-1],
               instance=a.instance_name or metadata("instance/name", "local"))
    STATE["log"] = setup_logging(not a.local)
    if a.db_url:                                     # local testing only
        make = lambda: sqlalchemy.create_engine(a.db_url, pool_pre_ping=True)  # noqa: E731
    else:
        from google.cloud import pubsub_v1, storage
        STATE["bucket"] = storage.Client().bucket(a.bucket)
        STATE["publisher"] = pubsub_v1.PublisherClient() if a.topic else None
        make = lambda: db.make_engine(a.sql_instance, a.db_user,  # noqa: E731
                                      db.get_password(a.project, a.db_secret), a.db_name, pool_size=8)
    STATE["engine"], result = db.connect_with_retry(make, lambda e: db.init_schema(e, CFG["instance"]))
    print("schema init:", json.dumps(result), flush=True)
    STATE["log"].info("schema init by %s: created=%s already_present=%s",
                      CFG["instance"], result["created"], result["already_present"],
                      extra={"json_fields": result})


def main():
    ap = argparse.ArgumentParser(description="HW10 file server")
    ap.add_argument("--port", type=int, default=80)
    ap.add_argument("--project", default="cedar-pottery-508921-u1")
    ap.add_argument("--bucket", default="cedar-pottery-508921-u1-pages")
    ap.add_argument("--prefix", default="pages/")
    ap.add_argument("--topic", default="", help="projects/P/topics/T")
    ap.add_argument("--sql-instance", help="Cloud SQL connection name project:region:instance")
    ap.add_argument("--db-name", default="hw10")
    ap.add_argument("--db-user", default="hw10app")
    ap.add_argument("--db-secret", default="hw10-db-password")
    ap.add_argument("--zone", default="")
    ap.add_argument("--instance-name", default="")
    ap.add_argument("--db-url", help=argparse.SUPPRESS)
    ap.add_argument("--local", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    setup(a)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), Handler)
    srv.daemon_threads = True
    srv.request_queue_size = 128
    print(f"HW10 file server {CFG['instance']} ({CFG['zone']}) on :{a.port}, "
          f"bucket={a.bucket}/{a.prefix}, db={a.sql_instance}/{a.db_name}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
