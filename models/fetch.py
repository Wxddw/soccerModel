"""Acquire public files locally. No raw third-party feeds in git."""

from pathlib import Path
import hashlib, json, subprocess, time, datetime as dt
from concurrent.futures import ThreadPoolExecutor

cache = Path(".cache")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def fetch(item):
    name, url = item
    path = cache / name
    if not path.exists():
        p = subprocess.run(
            ["curl", "--compressed", "--max-time", "25", "-fsSL", "--retry", "1", url],
            capture_output=True,
        )
        if p.returncode:
            return dict(file=name, url=url, error=p.returncode)
        path.write_bytes(p.stdout)
        time.sleep(0.4)
    return dict(
        file=name,
        url=url,
        sha256=sha(path.read_bytes()),
        bytes=path.stat().st_size,
        fetched_utc=dt.datetime.fromtimestamp(
            path.stat().st_mtime, dt.timezone.utc
        ).isoformat(),
    )


def run():
    cache.mkdir(exist_ok=True)
    tasks = [
        (s + "_" + l + ".csv", f"https://www.football-data.co.uk/mmz4281/{s}/{l}.csv")
        for s in ["2425", "2526", "2627"]
        for l in "E0 E1 E2 E3 EC D1 D2 I1 I2 SP1 SP2 F1 F2 N1 P1 B1 T1 G1 SC0 SC1 SC2 SC3".split()
    ]
    tasks += [
        (l + ".csv", "https://www.football-data.co.uk/new/" + l + ".csv")
        for l in ["JPN", "KOR"]
    ]
    tasks += [("fixtures.csv", "https://www.football-data.co.uk/fixtures.csv")]
    days = [dt.date(2026, 12, 13) - dt.timedelta(days=i) for i in range(29)]
    tasks += [
        (
            f"{d}_{game}.html",
            f"https://trade.500.com/jczq/?"
            + ("" if game == 269 else f"playid={game}&g=2&")
            + f"date={d}",
        )
        for d in days
        for game in (269, 272, 270, 271)
    ]
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(fetch, tasks))
    manifest = Path("data/manifests/sources.json")
    if manifest.exists():
        orig = {r["file"]: r for r in json.loads(manifest.read_text())}
        changed = [
            r["file"]
            for r in rows
            if r.get("sha256") != orig.get(r["file"], {}).get("sha256")
        ]
        if changed:
            raise ValueError(
                f"Source bytes differ, cannot claim identical snapshot: {changed}"
            )
    else:
        manifest.write_text(json.dumps(rows, indent=1))
    print(len(rows), [r["file"] for r in rows if "error" in r])


if __name__ == "__main__":
    run()
