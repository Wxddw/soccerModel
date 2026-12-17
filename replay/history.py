"""Replay published picks against existing labels, then reconcile with the ledger."""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = "wdl_single wdl_double hcp_single hcp_double goal_top3 goal_double score_top3 htft_top2 goal_top1 score_top1 htft_top1".split()


def unique(rows):
    index = {}
    for row in rows:
        if row["id"] in index:
            raise ValueError("duplicate " + row["id"])
        index[row["id"]] = row
    return index


def direction(diff):
    return "胜" if diff > 0 else "负" if diff < 0 else "平"


def score(p, label):
    h, a = map(int, label["ft"].split(":"))
    w = direction(h-a)
    j = direction(h-a+p["handicap"])
    t = label["hf"]
    if min(h, a) < 0 or len(t) != 2 or t[0] not in "胜平负" or t[1] != w:
        raise ValueError("inconsistent result")
    g = min(7, h+a)
    actual = [w,w,j,j,g,g,label["ft"],t,g,label["ft"],t]
    picks = [p[k] for k in FIELDS[:8]] + [p[k][:1] for k in FIELDS[4:8] if k != "goal_double"]
    return {k: int(v in choices) if choices else None
            for k,v,choices in zip(FIELDS, actual, picks, strict=True)}


def decode(line, revised):
    parts = line.split()
    if not revised:
        parts.pop(1)
    ident, handicap, *values = parts[:10]
    for i in (4, 5):
        values[i] = list(map(int, values[i].replace("/", "")))
    values[6] = values[6].split("、") if revised else [":".join(s) for s in values[6].split(",")]
    values[7] = values[7].replace("、", ",").split(",")
    return dict(zip(FIELDS[:8], values, strict=True), id=ident, handicap=int(handicap))


def replay():
    hashes = {}
    def read(path):
        data = (ROOT / path).read_bytes()
        hashes[path] = hashlib.sha256(data).hexdigest()
        return data.decode()
    def ledger(name):
        return list(csv.DictReader(read("validation/"+name+".csv").splitlines()))

    chat = ledger("chat")
    batches = {}
    for day, hour in [("10","2051"), ("11","1524")]:
        name = f"202612{day}_{hour}"
        snapshot = json.loads(read(f"data/chat_archive/{name}_reference.json"))
        labels = unique(r for r in chat if r["day"] == "2026-12-"+day and r["hour"] == hour)
        batches[name] = unique(snapshot["rows"]), labels, labels
    original = unique(ledger("1213"))
    for version in ("1213","1638"):
        lines = read(f"data/manifests/reference_{version}.txt").splitlines()
        revised = version == "1638"
        picks = unique(decode(line, revised) for line in lines if line.strip())
        batches["20261213_"+("1638" if revised else "first")] = (
            picks, original, unique(ledger(version)) if revised else original)

    rows, summary = [], {}
    for name, (picks, labels, expected) in batches.items():
        if not picks or picks.keys() != expected.keys() or not picks.keys() <= labels.keys():
            raise ValueError(name+" mismatched IDs")
        hits = {k: [] for k in FIELDS}
        for ident, p in picks.items():
            label = labels[ident]
            marks = score(p, label)
            for k, v in marks.items():
                if k in expected[ident]:
                    raw = expected[ident][k]
                    if v != (float(raw) if raw else None):
                        raise ValueError((name, ident, k, v, raw))
                if v is not None:
                    hits[k].append(v)
            rows.append(dict(batch=name, id=ident, fid=label["fid"], ft=label["ft"],
                             hf=label["hf"], handicap=p["handicap"],
                             picks={k:p[k] for k in FIELDS[:8]}, hits=marks))
        summary[name] = {k:f"{sum(v)}/{len(v)}" for k,v in hits.items()}
    return dict(scope="development_only", sha256=hashes, summary=summary, rows=rows)


if __name__ == "__main__":
    result = replay()
    if len(sys.argv) == 2:
        with open(sys.argv[1], "x", encoding="utf-8") as out:
            json.dump(result, out, indent=2, ensure_ascii=False)
    print("|指标|"+"|".join(result["summary"])+"|")
    print("|---|"+"---:|"*len(result["summary"]))
    for k in FIELDS:
        print("|"+k+"|"+"|".join(s[k] for s in result["summary"].values())+"|")
