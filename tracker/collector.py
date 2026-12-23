import json
import time
from concurrent.futures import ThreadPoolExecutor

from . import sources


def _try(fn):
    try:
        return fn(), None
    except Exception as e:  # one broken source must not stop the others
        return None, f"{type(e).__name__}: {e}"


def collect_once(con):
    jobs = {**sources.BOOKS, "usdinr": sources.usdinr}
    ts = time.time()
    with ThreadPoolExecutor(len(jobs)) as pool:
        results = dict(zip(jobs, pool.map(_try, jobs.values())))
    ok = []
    for name, (data, err) in results.items():
        if err:
            con.execute("INSERT INTO errors VALUES(?,?,?)", (ts, name, err))
        elif name == "usdinr":
            con.execute("INSERT INTO fx VALUES(?,?,?)", (ts, *data))
            ok.append(name)
        else:
            bids, asks, ets = data
            con.execute("INSERT INTO books VALUES(?,?,?,?,?)",
                        (ts, name, ets, json.dumps(bids), json.dumps(asks)))
            ok.append(name)
    con.commit()
    return ok, {n: e for n, (_, e) in results.items() if e}


def run(con, interval, minutes=None):
    end = time.time() + minutes * 60 if minutes else float("inf")
    while True:
        start = time.time()
        ok, bad = collect_once(con)
        print(time.strftime("%F %T"), "ok:", ",".join(ok), "failed:", bad or "none", flush=True)
        nxt = start + interval
        if nxt > end:
            return
        time.sleep(max(0, nxt - time.time()))
