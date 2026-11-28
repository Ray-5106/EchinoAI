"""Modern (continuous) Hopfield case memory - Ramsauer et al. 2020, "Hopfield Networks is All You Need".

Update rule:  xi_new = X^T softmax(beta * X xi)     (X = stored patterns, one per reference case)
Energy:       E(xi) = -lse(beta, X xi) + 0.5 xi^T xi + const

We use one retrieval step (which converges to a fixed point for well-separated patterns) to get:
  1. attention over stored cases -> top-k similar reference cases (case-based evidence)
  2. memory vote  -> label distribution = attention @ one_hot(labels)
  3. novelty      -> best cosine similarity / energy; low similarity = "unlike anything in memory"
"""
import numpy as np


def _l2n(a):
    a = np.asarray(a, dtype=float)
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    return a / np.maximum(n, 1e-9)


class HopfieldMemory:
    def __init__(self, beta=8.0, n_classes=None):
        self.beta = beta
        self.n_classes = n_classes

    def store(self, X, y, meta=None, count=None):
        self.X = _l2n(X)
        self.y = np.asarray(y)
        self.meta = meta if meta is not None else [{} for _ in range(len(y))]
        self.n_classes = self.n_classes or int(self.y.max()) + 1
        self.onehot = np.eye(self.n_classes)[self.y]
        # count = how many original cases a pattern stands for (after merging duplicates, see memory_care.py).
        # softmax(beta*X.q + log(count)) gives a merged pattern exactly the pull of its copies.
        self.count = np.ones(len(self.y)) if count is None else np.asarray(count, dtype=float)
        return self

    def append(self, x, label, meta=None):
        """Instant learning: one more pattern."""
        x = np.asarray(x, dtype=float).reshape(1, -1)
        nrm = float(np.linalg.norm(x))
        if abs(nrm - 1.0) > 1e-9:                   # already unit length -> store exactly as given
            x = x / max(nrm, 1e-9)
        self.X = np.vstack([self.X, x])
        self.y = np.append(self.y, label)
        self.onehot = np.eye(self.n_classes)[self.y]
        self.meta.append(meta or {})
        self.count = np.append(self._counts(), 1.0)
        return self

    def keep(self, idx, count):
        """Shrink to the patterns in idx with their new counts (after consolidation)."""
        self.X, self.y = self.X[idx], self.y[idx]
        self.onehot = np.eye(self.n_classes)[self.y]
        self.meta = [self.meta[i] for i in idx]
        self.count = np.asarray(count, dtype=float)
        return self

    def _counts(self):
        c = getattr(self, "count", None)          # models saved before counts existed
        return np.ones(len(self.y)) if c is None or len(c) != len(self.y) else c

    def calibrate_novelty(self, X_cal, pct=5):
        """Novelty threshold = pct-th percentile of best-match similarity on held-out in-distribution cases."""
        sims = [self.retrieve(x)["best_similarity"] for x in X_cal]
        self.novelty_threshold = float(np.percentile(sims, pct))
        return self.novelty_threshold

    def retrieve(self, xi, k=3, steps=1):
        q = _l2n(xi)
        for _ in range(steps):
            scores = self.beta * (self.X @ q) + np.log(self._counts())
            a = np.exp(scores - scores.max())
            a /= a.sum()
            q = _l2n(a @ self.X)            # Hopfield update (retrieved pattern)
        sims = self.X @ _l2n(xi)            # cosine similarity of the query to every stored case
        top = np.argsort(-a)[:k]
        z = self.beta * sims + np.log(self._counts())
        lse = (np.log(np.exp(z - z.max()).sum()) + z.max()) / self.beta
        energy = float(-lse + 0.5)          # unit-norm query -> 0.5*||xi||^2 = 0.5
        best = float(sims.max())
        thr = getattr(self, "novelty_threshold", None)
        return {
            "vote": a @ self.onehot,
            "top_k": [{"index": int(i), "label": int(self.y[i]), "weight": float(a[i]),
                       "similarity": float(sims[i]), "count": float(self._counts()[i]), **self.meta[i]} for i in top],
            "best_similarity": best,
            "energy": energy,
            "novel": (thr is not None and best < thr),
        }
