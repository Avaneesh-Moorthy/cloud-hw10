"""analyze.py - failover / recovery timing and per-backend ratio from a failover_test.sh run.

usage: python3 analyze.py ~/hw10_results
reads client.csv (lb_client.py), events.txt (STOP/START times of the VM, Cloud Shell clock),
health.log (health.py --watch), killed_vm.txt
"""
import csv
import os
import sys


def load(d):
    rows = list(csv.DictReader(open(os.path.join(d, "client.csv"))))
    for r in rows:
        r["t"] = float(r["epoch"])
        r["ok"] = r["status"] != "" and int(r["status"]) < 500
    ev = {}
    for line in open(os.path.join(d, "events.txt")):
        p = line.split()
        if len(p) >= 3:
            ev[p[0]] = (float(p[1]), float(p[2]))
    health = []
    if os.path.exists(os.path.join(d, "health.log")):
        for line in open(os.path.join(d, "health.log")):
            p = line.split()
            if not p:
                continue
            try:
                t = float(p[0])
            except ValueError:
                continue
            health.append((t, dict(x.split("=", 1) for x in p[1:] if "=" in x)))
    vm = open(os.path.join(d, "killed_vm.txt")).read().split()[0]
    return rows, ev, health, vm


def share(rows):
    ok = [r for r in rows if r["ok"]]
    c = {}
    for r in ok:
        c[r["instance"]] = c.get(r["instance"], 0) + 1
    return c, len(ok), len(rows) - len(ok)


def fmt_share(c, n):
    return ", ".join(f"{k} {v} ({v / n:.1%})" for k, v in sorted(c.items())) if n else "-"


def main(d):
    rows, ev, health, vm = load(d)
    kill = ev["KILL"][0]
    start = ev["START"][0] if "START" in ev else float("inf")
    zone_of = {r["instance"]: r["zone"] for r in rows if r["ok"]}
    p = lambda *a: print(*a)  # noqa: E731

    p(f"requests: {len(rows)}  (1 per second)   killed backend: {vm} ({zone_of.get(vm, '?')})")
    p()
    # ---------------------------------------------------------------- failover
    down = [r for r in rows if kill <= r["t"] < start]
    errs = [r for r in down if not r["ok"]]
    p("FAILOVER (web-server VM stopped with gcloud compute instances stop):")
    p(f"  stop command issued at t=0; VM reached TERMINATED at +{ev['KILL'][1] - kill:.1f} s")
    if errs:
        last = errs[-1]
        after_last = [r for r in down if r["t"] > last["t"] and r["ok"]]
        kinds = {}
        for e in errs:
            k = e["error"] or f"HTTP {e['status']}"
            kinds[k] = kinds.get(k, 0) + 1
        p(f"  failed requests after the stop: {len(errs)} of {len(down)}  "
          f"({', '.join(f'{k} x{v}' for k, v in sorted(kinds.items()))})")
        p(f"  first error   +{errs[0]['t'] - kill:5.1f} s after the stop")
        p(f"  last error    +{last['t'] - kill:5.1f} s after the stop")
        if after_last:
            p(f"  => ELAPSED FAILOVER TIME {after_last[0]['t'] - kill:.1f} s: every request from then on "
              f"was answered by the surviving backend  (target: < 60 s)")
    else:
        p("  no failed requests at all")
    h_down = next((t for t, s in health if t >= kill and s.get(vm) not in (None, "HEALTHY")), None)
    if h_down:
        p(f"  health check reported {vm} UNHEALTHY by +{h_down - kill:.1f} s "
          f"(health state polled every ~2-4 s)")
    p(f"  answered while down: {fmt_share(*share(down)[:2])}")
    p()
    # ---------------------------------------------------------------- recovery
    up = [r for r in rows if r["t"] >= start]
    back = next((r for r in up if r["ok"] and r["instance"] == vm), None)
    if start == float("inf"):
        p("RECOVERY: not tested (RESTART=0)")
    else:
        p("RECOVERY (VM started again with gcloud compute instances start):")
        p(f"  VM reached RUNNING at +{ev['START'][1] - start:.1f} s")
        if back:
            p(f"  first request answered by {vm} again: +{back['t'] - start:.1f} s after the start command")
        else:
            p(f"  {vm} did not receive traffic again before the client stopped")
        h_up = next((t for t, s in health if t >= start and s.get(vm) == "HEALTHY"), None)
        if h_up:
            p(f"  health check reported {vm} HEALTHY by +{h_up - start:.1f} s")
        p(f"  errors after the start: {sum(1 for r in up if not r['ok'])}")
    p()
    # ------------------------------------------------------------------ ratios
    before = [r for r in rows if r["t"] < kill]
    after = [r for r in up if back and r["t"] >= back["t"]]
    p("REQUESTS PER BACKEND (answered requests):")
    for name, part in [("before the stop", before), ("while one was down", down),
                       ("after it came back", after), ("whole run", rows)]:
        c, n, e = share(part)
        p(f"  {name:<20} {fmt_share(c, n)}   errors {e}")
    both = before + after
    c, n, _ = share(both)
    p(f"  {'both healthy':<20} {fmt_share(c, n)}")
    p()
    # ---------------------------------------------------------------- timeline
    p("TIMELINE (one character per request: a/b = backend zone letter, x = error;")
    p("          | K = VM stop issued, | S = VM start issued)")
    line, marks = "", {"K": kill, "S": start}
    for r in rows:
        for m, t in list(marks.items()):
            if r["t"] >= t:
                line += f"|{m}"
                del marks[m]
        line += (r["zone"][-1] if r["ok"] else "x")
    for i in range(0, len(line), 60):
        p("  " + line[i:i + 60])


if __name__ == "__main__":
    main(os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else "~/hw10_results"))
