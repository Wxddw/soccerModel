"""Verify bytes, replay original programs away from the frozen tree, and settle chat transcriptions."""

import json, hashlib, zipfile, tempfile, subprocess
from pathlib import Path


def read(p):
    return json.loads(Path(p).read_text())


def save(p, v):
    Path(p).write_text(
        json.dumps(v, indent=1, ensure_ascii=False, allow_nan=False) + "\n"
    )


def audit():
    blobs = read("archive/INTEGRITY.json")["verified_git_blobs"]
    for row in blobs:
        b = Path(row["path"]).read_bytes()
        assert hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest() == row["sha"]
    checks = {}
    for z in sorted(Path("archive").glob("*.zip")):
        with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(z) as f:
            for line in f.read("SHA256SUMS").decode().splitlines():
                h, name = line.split()
                # Audit manifest stores freeze/* while that zip has flat member names.
                assert hashlib.sha256(f.read(Path(name).name)).hexdigest() == h
            f.extractall(td)

            def run(*args):
                return subprocess.check_output(args, cwd=td)

            if "four_module" in z.name:
                out = json.loads(
                    run(
                        "python",
                        "replay.py",
                        "20261210_FREEZE.json",
                        "20261210_INPUT.json",
                        "20261210_SETTLED.json",
                    )
                )
                assert out == read(Path(td) / "20261210_AUDIT.json")
                checks["1412"] = out["summary"]
                checks["1412"]["wdl_n"] = sum(bool(r["wdl_pick"]) for r in out["rows"])
                checks["1412"]["score_top1"] = sum(
                    r["score_pick"][0] == r["ft"] for r in out["rows"]
                )
            else:
                run("node", "model.cjs", "20261210_INPUT.json", "new.json")
                run(
                    "node",
                    "replay.cjs",
                    "20261201_ARCHIVE.json",
                    "20261201_LABELS.json",
                    "other.json",
                )
                for a, b in [("new", "20261210_FREEZE"), ("other", "20261201_REPLAY")]:
                    assert read(Path(td) / (a + ".json")) == read(
                        Path(td) / (b + ".json")
                    )
            checks[z.stem] = len(f.read("SHA256SUMS").splitlines())
    checks["git_blobs"] = len(blobs)
    checks["inventory"] = len(read("archive/library_inventory.json")["items"])
    refs = read("data/chat_archive/20261205_20261210_metrics_reference.json")
    checks["reference_denominators"] = {
        d: [v[1] if v else None for v in m] for d, n, m in refs["dates"]
    }
    print(checks)
    save("validation/archive.json", checks)


def side(diff):
    return "胜" if diff > 0 else "负" if diff < 0 else "平"


def settle(r, ft, htft):
    h, a = map(int, ft.split(":"))
    w = side(h - a)
    j = side(h - a + r["handicap"])
    g = min(7, h + a)
    hit = {}
    for k, t in zip(
        (
            "wdl_single",
            "wdl_double",
            "hcp_single",
            "hcp_double",
            "goal_top3",
            "goal_double",
            "score_top3",
            "htft_top2",
        ),
        (w, w, j, j, g, g, ft, htft),
    ):
        v = r[k]
        hit[k] = int(t in v) if v and t is not None else None
    return hit


if __name__ == "__main__":
    audit()
