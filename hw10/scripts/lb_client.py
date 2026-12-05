"""
lb_client.py - HW8 client.

Sends the same kind of requests as the course's http-client (HW3/HW4):
    GET /[<bucket>/]<webdir>/<N>.html       N random in [0, -i]
    headers X-country, X-client-IP, X-gender, X-age, X-income, X-time (random values)
but at a fixed rate (default 1 request per second), a NEW TCP connection per request,
and for every request it prints the X-Zone / X-Instance response headers added by the
HW8 server, so you can see which backend VM behind the load balancer answered.

A request counts as an ERROR when no HTTP response arrives (connection refused, reset,
timeout) or the status is 5xx. 400 (banned country) / 404 are normal answers from a
healthy server and are counted as served.

usage:
  python3 lb_client.py -d <LB_IP> [-p 80] [-b none] [-w pages] [-i 11999] [-r SEED]
                       [-n 0] [--interval 1.0] [--timeout 2.0] [--csv out.csv]
  -n 0 = run until Ctrl+C / SIGTERM; a summary (requests per zone, errors) is printed at the end.
"""
import argparse
import csv
import datetime
import http.client
import random
import signal
import socket
import sys
import time

COUNTRIES = [
    "Afghanistan", "Albania", "Algeria", "Argentina", "Armenia", "Australia", "Austria",
    "Bangladesh", "Belgium", "Bolivia", "Brazil", "Bulgaria", "Burkina Faso", "Cambodia",
    "Cameroon", "Canada", "Chile", "China", "Colombia", "Costa Rica", "Croatia", "Cuba",
    "Czech Republic", "Denmark", "Ecuador", "Egypt", "Estonia", "Ethiopia", "Finland",
    "France", "Germany", "Ghana", "Greece", "Guatemala", "Guinea", "Honduras", "Hungary",
    "Iceland", "India", "Indonesia", "Iran", "Iraq", "Ireland", "Israel", "Italy", "Jamaica",
    "Japan", "Jordan", "Kenya", "Latvia", "Lebanon", "Libya", "Lithuania", "Madagascar",
    "Malaysia", "Mali", "Mexico", "Mongolia", "Morocco", "Myanmar", "Nepal", "Netherlands",
    "New Zealand", "Nigeria", "North Korea", "Norway", "Pakistan", "Panama", "Peru",
    "Philippines", "Poland", "Portugal", "Romania", "Rwanda", "Saint Lucia", "Saudi Arabia",
    "Senegal", "Singapore", "South Africa", "South Korea", "Spain", "Sri Lanka", "Sudan",
    "Sweden", "Switzerland", "Syria", "Thailand", "Tunisia", "Turkey", "Uganda", "Ukraine",
    "United Kingdom", "United States", "Uruguay", "Venezuela", "Vietnam", "Zambia", "Zimbabwe",
]
AGES = ["0-16", "17-25", "26-35", "36-45", "46-55", "56-65", "66-75", "76+"]
INCOMES = ["0-10k", "10k-20k", "20k-40k", "40k-60k", "60k-100k", "100k-150k", "150k-250k", "250k+"]

STOP = False


def handle_stop(signum, frame):
    global STOP
    STOP = True


def make_request(rng, args):
    n = rng.randint(0, args.max_index)
    parts = ([] if args.bucket in ("", "none") else [args.bucket]) + \
            ([] if args.webdir in ("", "none") else [args.webdir]) + [f"{n}.html"]
    path = "/" + "/".join(parts)
    headers = {
        "X-country": rng.choice(COUNTRIES),
        "X-client-IP": ".".join(str(rng.randint(1, 254)) for _ in range(4)),
        "X-gender": rng.choice(["Male", "Female"]),
        "X-age": rng.choice(AGES),
        "X-income": rng.choice(INCOMES),
        "X-time": datetime.datetime.now().strftime("%Y-%m-%d %H:00:00"),
        "Connection": "close",
    }
    return path, headers


def send(args, path, headers):
    """-> (status or None, zone, instance, error text)"""
    conn = http.client.HTTPConnection(args.domain, args.port, timeout=args.timeout)
    try:
        conn.request("GET", path, headers=headers)
        r = conn.getresponse()
        r.read()
        return r.status, r.getheader("X-Zone", "-"), r.getheader("X-Instance", "-"), ""
    except (ConnectionRefusedError, ConnectionResetError) as e:
        return None, "-", "-", type(e).__name__
    except (socket.timeout, TimeoutError):
        return None, "-", "-", "Timeout"
    except (OSError, http.client.HTTPException) as e:
        return None, "-", "-", type(e).__name__
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-d", "--domain", required=True, help="load balancer IP / host name")
    ap.add_argument("-p", "--port", type=int, default=80)
    ap.add_argument("-b", "--bucket", default="none", help="bucket part of the path ('none' to omit)")
    ap.add_argument("-w", "--webdir", default="pages", help="folder part of the path")
    ap.add_argument("-i", "--max-index", type=int, default=11999, help="highest file number")
    ap.add_argument("-n", "--num-requests", type=int, default=0, help="0 = until stopped")
    ap.add_argument("-r", "--seed", type=int, default=1)
    ap.add_argument("--interval", type=float, default=1.0, help="seconds between requests")
    ap.add_argument("--timeout", type=float, default=2.0, help="per-request timeout (s)")
    ap.add_argument("--csv", help="also write every request to this CSV file")
    args = ap.parse_args()

    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)
    rng = random.Random(args.seed)
    out = None
    if args.csv:
        out = open(args.csv, "w", newline="")
        w = csv.writer(out)
        w.writerow(["epoch", "time", "seq", "status", "zone", "instance", "latency_ms", "error", "path"])

    per_zone, errors, sent = {}, 0, 0
    start = time.time()
    print(f"sending 1 request every {args.interval}s to http://{args.domain}:{args.port}  (Ctrl+C to stop)",
          flush=True)
    while not STOP and (args.num_requests == 0 or sent < args.num_requests):
        path, headers = make_request(rng, args)
        t0 = time.time()
        status, zone, inst, err = send(args, path, headers)
        ms = (time.time() - t0) * 1000
        sent += 1
        stamp = datetime.datetime.fromtimestamp(t0).strftime("%H:%M:%S.%f")[:-3]
        if status is None or status >= 500:
            errors += 1
            print(f"{stamp}  #{sent:<4} ERROR {err or status:<22} {ms:7.0f} ms  {path}", flush=True)
        else:
            per_zone[zone] = per_zone.get(zone, 0) + 1
            print(f"{stamp}  #{sent:<4} {status}  zone={zone:<15} {inst:<12} {ms:7.0f} ms  {path}",
                  flush=True)
        if out:
            w.writerow([f"{t0:.3f}", stamp, sent, status or "", zone, inst, f"{ms:.0f}", err, path])
            out.flush()
        # fixed rate: the k-th request starts at start + k*interval
        delay = start + sent * args.interval - time.time()
        while delay > 0 and not STOP:
            time.sleep(min(delay, 0.2))
            delay = start + sent * args.interval - time.time()

    ok = sum(per_zone.values())
    print(f"\n=== summary: {sent} requests, {ok} answered, {errors} errors")
    for z, c in sorted(per_zone.items()):
        print(f"    {z:<16} {c:5d}  ({c / ok:6.1%} of answered)")
    if out:
        out.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
