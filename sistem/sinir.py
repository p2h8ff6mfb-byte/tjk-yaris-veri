"""Sinir ağı (26 Aralık 2026): koşudaki bütün atlara aynı anda bakıp sıralar.

Her at önce ayrı okunur, sonra dikkat katmanıyla rakipleriyle karşılaştırılır. Ağaç modellerinden farklı hata yaptığı için karışıma
katılınca daha isabetli: Eylül 2024 - Aralık 2026, 14.335 koşu ileri test, t 4,2 ve üç dönemde de artı.
Eğitim jax ile, tahmin yalnız numpy ile yapılır.
"""
import numpy as np

D, TOHUM, TUR, YIGIN = 96, (0, 1, 2), 9, 128


def _sira(d):
    rc = np.unique(d.rid.values, return_inverse=True)[1]
    o = np.argsort(rc, kind="stable")
    b = np.r_[True, rc[o][1:] != rc[o][:-1]]
    s = np.flatnonzero(b)
    poz = np.empty(len(d), int)
    poz[o] = np.arange(len(d)) - s[np.cumsum(b) - 1]
    return rc, poz


class SinirAgi:
    def __init__(self, sutunlar, tohumlar=TOHUM, tur=TUR):
        self.f, self.tohumlar, self.tur = list(sutunlar), tohumlar, tur

    def _girdi(self, d):
        """Her sütun: eğitimdeki yüzdelik yeri (-1,5..1,5, eksikler 0) ve koşu ortalamasından farkı."""
        rc, poz = _sira(d)
        X = d[self.f].values.astype("float32")
        U, R = np.zeros_like(X), np.zeros_like(X)
        for j, q in enumerate(self.q):
            v = X[:, j]
            if len(q) > 1:
                U[:, j] = np.nan_to_num(np.interp(v, q, np.linspace(-1.5, 1.5, len(q))))
            ok = ~np.isnan(v)
            mu = np.bincount(rc, np.where(ok, U[:, j], 0)) / np.maximum(np.bincount(rc, ok), 1)
            R[:, j] = np.where(ok, U[:, j] - mu[rc], 0)
        if not hasattr(self, "degisen"):
            self.degisen = R.std(0) > .02
        Z = np.c_[U, R[:, self.degisen]].astype("float32")
        T = np.zeros((rc.max() + 1, poz.max() + 1, Z.shape[1]), "float32")
        m = np.zeros(T.shape[:2], bool)
        T[rc, poz], m[rc, poz] = Z, True
        return T, m, rc, poz

    def fit(self, tr):
        import jax
        import jax.numpy as jnp
        import optax
        X = tr[self.f].values.astype("float32")
        self.q = [np.unique(np.nanquantile(v, np.linspace(0, 1, 101))) if not np.isnan(v).all() else np.zeros(1) for v in X.T]
        del X
        T, m, rc, poz = self._girdi(tr)
        od = np.full(m.shape, 99., "float32")
        od[rc, poz] = np.nan_to_num(tr.order.values.astype("float32"), nan=99)
        nf = T.shape[2]

        def bas(k):
            ks = jax.random.split(k, 12)
            g = lambda a, b, i, sc=1.: jax.random.normal(ks[i], (a, b)) * sc * np.sqrt(1 / a)
            return dict(a=g(nf, 192, 0), ab=jnp.zeros(192), b=g(192, D, 1), bb=jnp.zeros(D), q=g(D, D, 2), k=g(D, D, 3), v=g(D, D, 4),
                        c=g(3 * D, 64, 5), cb=jnp.zeros(64), o=g(64, 1, 6, .1), ln=g(nf, 1, 7, .01))

        def kayip(p, x, m, o, k):
            k1, k2, k3 = jax.random.split(k, 3)
            at = lambda kk, t, r, sekil=None: t * jax.random.bernoulli(kk, 1 - r, sekil or t.shape) / (1 - r)
            u = _ileri(p, at(k1, x, .15, (x.shape[0], 1, x.shape[2])), m, jnp, jax.nn.gelu, lambda h: at(k2, h, .35), lambda z: at(k3, z, .35))
            L = 0.
            for s, a in enumerate((1., .6, .4, .25), 1):
                y = (o == s) * 1.
                lp = jax.nn.log_softmax(jnp.where(m & (o >= s), u, -1e9), 1)
                L -= a * (jnp.where(y > 0, lp, 0) * y).sum(1) / jnp.maximum(y.sum(1), 1)
            return L.mean()

        self.p = []
        for tohum in self.tohumlar:
            k, rg = jax.random.PRNGKey(tohum), np.random.default_rng(tohum)
            p, n = bas(k), max(len(T) // YIGIN * self.tur, 10)
            opt = optax.adamw(optax.warmup_cosine_decay_schedule(1e-4, 1.5e-3, n // 10, n, 1e-5), weight_decay=.08)
            st = opt.init(p)

            @jax.jit
            def adim(p, st, x, m, o, k):
                g = jax.grad(kayip)(p, x, m, o, k)
                u, st = opt.update(g, st, p)
                return optax.apply_updates(p, u), st
            for _ in range(self.tur):
                pr = rg.permutation(len(T))
                for i in range(0, max(len(pr) // YIGIN, 1) * YIGIN, YIGIN):
                    b = np.sort(pr[i:i + YIGIN])
                    k, k2 = jax.random.split(k)
                    p, st = adim(p, st, T[b], m[b], od[b], k2)
            self.p.append({a: np.asarray(v) for a, v in p.items()})
        return self

    def puan(self, d):
        T, m, rc, poz = self._girdi(d)
        gelu = lambda x: .5 * x * (1 + np.tanh(np.sqrt(2 / np.pi) * (x + .044715 * x ** 3)))      # jax'ın varsayılan yaklaşık gelu'su
        u = np.zeros(m.shape)
        for i in range(0, len(T), 512):
            u[i:i + 512] = np.mean([_ileri(p, T[i:i + 512], m[i:i + 512], np, gelu) for p in self.p], 0)
        return u[rc, poz]


def _ileri(p, x, m, np_, gelu, d1=lambda h: h, d2=lambda z: z):
    h = gelu(d1(gelu(x @ p["a"] + p["ab"])) @ p["b"] + p["bb"])
    M4 = lambda t: t.reshape(t.shape[0], t.shape[1], 4, -1).transpose(0, 2, 1, 3)
    a = M4(h @ p["q"]) @ M4(h @ p["k"]).transpose(0, 1, 3, 2) / np.sqrt(D / 4).astype("float32")
    a = np_.where(m[:, None, None, :], a, -1e9)
    a = np_.exp(a - a.max(-1, keepdims=True))
    a = a / a.sum(-1, keepdims=True)
    y = (a @ M4(h @ p["v"])).transpose(0, 2, 1, 3).reshape(h.shape)
    mu = (h * m[..., None]).sum(1, keepdims=True) / m.sum(1)[:, None, None]
    z = d2(gelu(np_.concatenate([h, y, h - mu], -1) @ p["c"] + p["cb"]))
    return (z @ p["o"] + x @ p["ln"])[..., 0]
