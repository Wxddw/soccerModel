from pathlib import Path
import re, hashlib, sys
from .archive import save


def verify(path):
    b = Path(path).read_bytes()
    text = b.decode().replace("*", "").replace(chr(92), "")

    def table(title):
        start = text.index(title)
        return [
            [a.strip() for a in l.split("|")[1:-1]]
            for l in text[start:].splitlines()
            if l.startswith("| 0")
        ][:20]

    w = table("六、今日参考冻结总表")
    g = table("进球数、比分及半全场")
    j = table("四、EMC精确净胜差专项分析")
    odds = re.findall(
        r"^(0\d\d) [^\n]+\s+([\d.]+)%\s+([\d.]+)%\s+([\d.]+)%", text, re.M
    )
    raw = Path("data/manifests/reference_1213.txt").read_text().splitlines()
    assert len(raw) == len(w) == len(g) == len(j) == len(odds) == 20
    for r, x, y, z, q in zip(raw, w, g, j, odds):
        assert x[0] == y[0] == z[0] == q[0] and x[4][:-1] == z[1]
        line = [
            x[0],
            str(int(z[1])),
            x[2],
            x[3],
            x[4][-1],
            x[5],
            y[1].replace("/", ""),
            y[2].replace("/", ""),
            y[3].replace(":", "").replace("、", ","),
            y[4].replace("、", ","),
            *q[1:],
            *[s.rstrip("%") for s in z[2:]],
        ]
        assert line == r.split()[:1] + r.split()[2:], (line, r)
    save(
        "data/manifests/paste_check.json",
        dict(
            sha256=hashlib.sha256(b).hexdigest(),
            bytes=len(b),
            verified_candidates=160,
            verified_probabilities=120,
            lines=20,
            published_at=None,
        ),
    )


if __name__ == "__main__":
    verify(sys.argv[1])
