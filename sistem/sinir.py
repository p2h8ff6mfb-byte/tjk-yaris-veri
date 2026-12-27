"""Sinir ağı: koşudaki bütün atlara aynı anda bakıp sıralar.

Her atın iki girdisi var: bugünkü etkenleri ve son 8 koşusu tek tek (dizi.py, 27 Aralık 2026). Ağ, bugünkü koşuya bakarak eski koşulardan
hangilerine ne kadar önem vereceğini kendisi seçer, sonra atı rakipleriyle karşılaştırır. Ağaç modellerinden farklı hata yaptığı için karışıma
katılınca daha isabetli. İleri test Eylül 2024 - Aralık 2026, 14.335 koşu: eski koşular eklenince önceki ağa göre t 5,4, üç dönemde de artı.
Eğitim jax ile, tahmin yalnız numpy ile yapılır.
"""
import numpy as np

from .dizi import K, N, SUTUN

D, E, TOHUM, TUR, YIGIN = 96, 48, (0, 1, 2), 9, 128


class SinirAgi:
    def __init__(self, sutunlar, tohumlar=TOHUM, tur=TUR):
        self.f, self.tohumlar, self.tur = list(sutunlar), tohumlar, tur

    def _girdi(self, d):
        """Her sütun: eğitimdeki yüzdelik yeri (-1,5..1,5, eksikler 0) ve koşu ortalamasından farkı. Dönüş: at satırları, eski koşular, koşu x sıra dizini."""
        rc = np.unique(d.rid.values, return_inverse=True)[1]
        o = np.argsort(rc, kind="stable")
        b = np.r_[True, rc[o][1:] != rc[o][:-1]]
        poz = np.empty(len(d), int)
        poz[o] = np.arange(len(d)) - np.flatnonzero(b)[np.cumsum(b) - 1]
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
        J = d[SUTUN].values.astype("float16").reshape(len(d), K, N)
        ix, m = np.zeros((rc.max() + 1, poz.max() + 1), int), np.zeros((rc.max() + 1, poz.max() + 1), bool)
        ix[rc, poz], m[rc, poz] = np.arange(len(d)), True
        return (Z, np.nan_to_num(J), ~np.isnan(J[:, :, 0]), ix, m), rc, poz

    @staticmethod
    def _yigin(G, b):
        Z, J, var, ix, m = G
        i, mb = ix[b], m[b]
        return Z[i] * mb[..., None], mb, J[i].astype("float32") * mb[..., None, None], var[i] & mb[..., None]

    def fit(self, tr):
        import jax
        import jax.numpy as jnp
        import optax
        X = tr[self.f].values.astype("float32")
        self.q = [np.unique(np.nanquantile(v, np.linspace(0, 1, 101))) if not np.isnan(v).all() else np.zeros(1) for v in X.T]
        del X
        G, rc, poz = self._girdi(tr)
        od = np.full(G[4].shape, 99., "float32")
        od[rc, poz] = np.nan_to_num(tr.order.values.astype("float32"), nan=99)
        nf, nr = G[0].shape[1], len(od)

        def bas(k):
            ks = jax.random.split(k, 16)
            g = lambda a, b, i, sc=1.: jax.random.normal(ks[i], (a, b)) * sc * np.sqrt(1 / a)
            return dict(a=g(nf, 192, 0), ab=jnp.zeros(192), b=g(192 + 2 * E, D, 1), bb=jnp.zeros(D), q=g(D, D, 2), k=g(D, D, 3), v=g(D, D, 4),
                        c=g(3 * D, 64, 5), cb=jnp.zeros(64), o=g(64, 1, 6, .1), ln=g(nf, 1, 7, .01),
                        t1=g(N, E, 8), t1b=jnp.zeros(E), t2=g(E, E, 9), t2b=jnp.zeros(E), tq=g(192, E, 10), tk=g(E, E, 11), tl=g(E, 1, 12, .1))

        def kayip(p, x, m, t, v, o, k):
            k1, k2, k3, k4 = jax.random.split(k, 4)
            at = lambda kk, t, r, sekil=None: t * jax.random.bernoulli(kk, 1 - r, sekil or t.shape) / (1 - r)
            u = _ileri(p, at(k1, x, .15, (x.shape[0], 1, x.shape[2])), m, t, v & jax.random.bernoulli(k4, .88, v.shape), jnp, jax.nn.gelu,
                       lambda h: at(k2, h, .35), lambda z: at(k3, z, .35))
            L = 0.
            for s, a in enumerate((1., .6, .4, .25), 1):
                y = (o == s) * 1.
                lp = jax.nn.log_softmax(jnp.where(m & (o >= s), u, -1e9), 1)
                L -= a * (jnp.where(y > 0, lp, 0) * y).sum(1) / jnp.maximum(y.sum(1), 1)
            return L.mean()

        self.p = []
        for tohum in self.tohumlar:
            k, rg = jax.random.PRNGKey(tohum), np.random.default_rng(tohum)
            p, n = bas(k), max(nr // YIGIN * self.tur, 10)
            opt = optax.adamw(optax.warmup_cosine_decay_schedule(1e-4, 1.5e-3, n // 10, n, 1e-5), weight_decay=.08)
            st = opt.init(p)

            @jax.jit
            def adim(p, st, x, m, t, v, o, k):
                g = jax.grad(kayip)(p, x, m, t, v, o, k)
                u, st = opt.update(g, st, p)
                return optax.apply_updates(p, u), st
            for _ in range(self.tur):
                pr = rg.permutation(nr)
                for i in range(0, max(len(pr) // YIGIN, 1) * YIGIN, YIGIN):
                    b = np.sort(pr[i:i + YIGIN])
                    k, k2 = jax.random.split(k)
                    p, st = adim(p, st, *self._yigin(G, b), od[b], k2)
            self.p.append({a: np.asarray(v) for a, v in p.items()})
        return self

    def puan(self, d):
        G, rc, poz = self._girdi(d)
        gelu = lambda x: .5 * x * (1 + np.tanh(np.sqrt(2 / np.pi) * (x + .044715 * x ** 3)))      # jax'ın varsayılan yaklaşık gelu'su
        u = np.zeros(G[4].shape)
        for i in range(0, len(u), 256):
            y = self._yigin(G, np.arange(i, min(i + 256, len(u))))
            u[i:i + 256] = np.mean([_ileri(p, *y, np, gelu) for p in self.p], 0)
        return u[rc, poz]


def _ileri(p, x, m, t, v, np_, gelu, d1=lambda h: h, d2=lambda z: z):
    """x: koşu x at x etken, m: at var mı, t: koşu x at x eski koşu x ölçü, v: eski koşu var mı."""
    kok = lambda n: np.sqrt(n).astype("float32")

    def agirlik(a, ok):
        a = np_.where(ok, a, -1e9)
        a = np_.exp(a - a.max(-1, keepdims=True))
        return a / a.sum(-1, keepdims=True)
    z = gelu(x @ p["a"] + p["ab"])
    e = gelu(gelu(t @ p["t1"] + p["t1b"]) @ p["t2"] + p["t2b"])
    var = v.any(-1, keepdims=True)
    s1 = ((e @ p["tk"]) @ (z @ p["tq"])[..., None])[..., 0] / kok(E)                                  # bugünkü koşuya göre önem
    s2 = (e @ p["tl"])[..., 0] - .15 * np.arange(K, dtype="float32")                                    # kendi başına önem, yeni koşu önde
    ozet = [(e * (agirlik(s, v) * var)[..., None]).sum(2) for s in (s1, s2)]
    h = gelu(d1(np_.concatenate([z] + ozet, -1)) @ p["b"] + p["bb"])
    M4 = lambda t: t.reshape(t.shape[0], t.shape[1], 4, -1).transpose(0, 2, 1, 3)
    a = agirlik(M4(h @ p["q"]) @ M4(h @ p["k"]).transpose(0, 1, 3, 2) / kok(D / 4), m[:, None, None, :])
    y = (a @ M4(h @ p["v"])).transpose(0, 2, 1, 3).reshape(h.shape)
    mu = (h * m[..., None]).sum(1, keepdims=True) / m.sum(1)[:, None, None]
    z = d2(gelu(np_.concatenate([h, y, h - mu], -1) @ p["c"] + p["cb"]))
    return (z @ p["o"] + x @ p["ln"])[..., 0]
