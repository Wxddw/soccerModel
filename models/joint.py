import numpy as np
from scipy.special import gammaincinv, gammaln
from scipy.stats import binom
from scipy.signal import convolve2d

N = 25
H, A = np.indices((N, N)).reshape(2, -1)
D = H - A
W = 1 - np.sign(D)
M = 4 - np.clip(D, -4, 4)
G = np.minimum(H + A, 7)
O = (G < 3).astype(int)
K = np.arange(N)


def norm(a):
    return a / a.sum(1, keepdims=True)


def check(p):
    if not np.isfinite(p).all() or np.min(p) < 0 or np.max(abs(p.sum(1) - 1)) > 1e-8:
        raise ValueError("invalid probability")


def devig(odds, how="inverse"):
    odds = np.asarray(odds, float)
    if not (odds > 1).all():
        raise ValueError("invalid odds")
    r = 1 / odds
    if not ((r > 0) & (r < 1)).all():
        raise ValueError("invalid odds")
    if how == "inverse":
        return norm(r)
    if how not in ("power", "shin", "or"):
        raise ValueError(how)
    lo = np.zeros((len(r), 1))
    hi = lo + (0.999999 if how == "shin" else 10.0)
    for _ in range(50):
        v = (lo + hi) * 0.5
        if how == "power":
            p = r**v
        if how == "or":
            p = r / (r + v * (1 - r))
        if how == "shin":
            a = r * r / r.sum(1, keepdims=True)
            p = 2 * a / (np.sqrt(v * v + 4 * (1 - v) * a) + v)
        high = p.sum(1, keepdims=True) > 1
        lo = np.where(high, v, lo)
        hi = np.where(high, hi, v)
    if how == "shin":
        p = np.where(r.sum(1, keepdims=True) < 1, r, p)
    return norm(p)


def group(q, idx):
    return q @ np.eye(int(idx.max()) + 1)[idx]


def project(q, idx, p):
    check(p)
    return q * (p / group(q, idx))[:, idx]


def ipf(q, w, o):
    # Iteration on the sufficient 3 x 2 table avoids repeated full-grid rescaling.
    check(w)
    check(o)
    cells = W * 2 + O
    seed = group(q, cells).reshape(-1, 3, 2)
    v = seed.copy()
    for it in range(100):
        v *= w[:, :, None] / v.sum(2, keepdims=True)
        v *= o[:, None, :] / v.sum(1, keepdims=True)
        if np.max(abs(v.sum(2) - w)) < 1e-11:
            break
    err = np.max(abs(v.sum(2) - w), axis=1)
    if err.max() > 1e-8:
        raise ValueError("IPF incompatible")
    return q * (v / seed).reshape(-1, 6)[:, cells]


def pmf(mu, shape=0):
    l = np.asarray(mu).reshape(-1, 1)
    if shape:
        a = shape
        return np.exp(
            gammaln(K + a)
            - gammaln(a)
            - gammaln(1 + K)
            + a * np.log(a / (a + l))
            + K * np.log(l / (a + l))
        )
    return np.exp(K * np.log(l) - l - gammaln(1 + K))


def rates(w, o):
    total = gammaincinv(3, o[:, 0])
    share = np.clip(0.5 + 0.46 * (w[:, 0] - w[:, 2]), 0.15, 0.85)
    return total * share, total * (1 - share)


def seed(h, a, kind="pois", v=0):
    b = np.minimum(v, np.minimum(h, a) * 0.8) if kind == "biv" else 0
    shape = v if kind == "nb" else 0
    ph, pa = pmf(h - b, shape), pmf(a - b, shape)
    if kind == "zip":
        for p in (ph, pa):
            p *= 1 - v
            p[:, 0] += v
    q = ph[:, :, None] * pa[:, None, :]
    if kind == "biv":
        pb = pmf(b)
        x = q * pb[:, 0, None, None]
        for i in range(1, N):
            x[:, i:, i:] += q[:, :-i, :-i] * pb[:, i, None, None]
        q = x
    if kind == "dc":
        q[:, 0, 0] *= 1 - h * a * v
        q[:, 0, 1] *= 1 + h * v
        q[:, 1, 0] *= 1 + a * v
        q[:, 1, 1] *= 1 - v
    if (q < 0).any():
        raise ValueError(kind)
    return q.reshape(-1, N * N)


def overflow(q):
    # raw mass outside 0..24; exact at machine precision
    loss = np.maximum(0, 1 - q.sum(1))
    if loss.max() > 1e-5:
        raise ValueError("enlarge support")
    return loss


def handicap(q, lines):
    lines = np.broadcast_to(lines, (len(q),))
    if not np.logical_and(lines % 1 == 0, np.abs(lines) < 4).all():
        raise ValueError("need integer JC line in -3..3")
    labels = 1 - np.sign(D + lines[:, None])
    j = np.column_stack([(q * (labels == i)).sum(1) for i in range(3)])
    m = group(q, M)
    for line in np.unique(lines):
        mask = lines == line
        np.testing.assert_allclose(
            j[mask],
            group(m[mask], 1 - np.sign(4 - np.arange(9) + int(line))),
            atol=1e-10,
        )
    return j


def fixed(f=0.45):
    b = binom.pmf(K[None, :], K[:, None], f)
    return np.stack(
        [(b @ (W.reshape(N, N) == i) @ b.T).ravel() for i in range(3)], axis=1
    )


def transition(train):
    # Fit HT share and second-half multipliers by half-time lead state.
    ht = train[["HTHG", "HTAG"]].values
    ft = train[["FTHG", "FTAG"]].values
    if not len(ft) or (ft.sum(0) == 0).any():
        raise ValueError("insufficient scoring data")
    share = np.clip(ht.sum(0) / ft.sum(0), 1e-5, 1 - 1e-5)
    sign = np.sign(ht[:, 0] - ht[:, 1])
    second = ft - ht
    mean = np.maximum(second.mean(0), 1e-8)
    ratio = []
    for i in (-1, 0, 1):
        y = second[sign == i]
        ratio.append((y.sum(0) + 100 * mean) / ((len(y) + 100) * mean))
    return dict(share=share.tolist(), second=np.array(ratio).tolist())


def bridge(par, h, a):
    # Six 15-minute transitions. First three share an intensity, last three
    # depend on current lead. Condition on exact FT, never observed HT.
    base = np.array([h, a])
    f = np.array(par["share"])

    def step(rate):
        x = pmf(rate / 3)
        return x[0, :, None] * x[1, None, :]

    def advance(p, k):
        return convolve2d(p, k, mode="full")[:N, :N]

    state = np.zeros((N, N))
    state[0, 0] = 1
    for _ in range(3):
        state = advance(state, step(base * f))
    path = np.stack([state * (W.reshape(N, N) == i) for i in range(3)])
    kernels = [step(base * (1 - f) * mult) for mult in par["second"]]
    for _ in range(3):
        path = np.stack(
            [
                sum(
                    advance(p * (np.sign(D).reshape(N, N) == i - 1), k)
                    for i, k in enumerate(kernels)
                )
                for p in path
            ]
        )
    return norm(path.reshape(3, -1).T)


def htft(q, par=None):
    if par is None:
        return q @ (fixed()[:, :, None] * np.eye(3)[W, None, :]).reshape(N * N, 9)
    idx = np.digitize(q @ D, [-0.75, -0.25, 0.25, 0.75])
    result = np.zeros((len(q), 9))
    for i in np.unique(idx):
        mask = idx == i
        h, a = [(0.7, 1.9), (1.0, 1.5), (1.3, 1.3), (1.5, 1.0), (1.9, 0.7)][i]
        b = bridge(par, h, a)
        result[mask] = q[mask] @ (b[:, :, None] * np.eye(3)[W, None, :]).reshape(
            N * N, 9
        )
    return result


def aggregate(q, par=None, lines=None):
    out = dict(w=group(q, W), g=group(q, G), m=group(q, M), s=q, t=htft(q, par))
    if lines is not None:
        out["j"] = handicap(q, lines)
    for p in out.values():
        check(p)
    np.testing.assert_allclose(out["w"], out["t"].reshape(-1, 3, 3).sum(1), atol=1e-9)
    np.testing.assert_allclose(out["g"][:, 7], q[:, H + A >= 7].sum(1), atol=1e-10)
    return out
