"""Modern (continuous) Hopfield case memory - Ramsauer et al. 2020, "Hopfield Networks is All You Need".

Update rule:  xi_new = X^T softmax(beta * X xi)     (X = stored patterns, one per reference case)
Energy:       E(xi) = -lse(beta, X xi) + 0.5 xi^T xi + const

We use one retrieval step (which converges to a fixed point for well-separated patterns) to get:
  1. attention over stored cases -> top-k similar reference cases (case-based evidence)
  2. memory vote  -> label distribution = attention @ one_hot(labels)
  3. novelty      -> best cosine similarity / energy; low similarity = "unlike anything in memory"
Owner: Claude v1, Friend integrates.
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

    def store(self, X, y, meta=None):
        self.X = _l2n(X)
        self.y = np.asarray(y)
        self.meta = meta if meta is not None else [{} for _ in range(len(y))]
        self.n_classes = self.n_classes or int(self.y.max()) + 1
        self.onehot = np.eye(self.n_classes)[self.y]
        return self

    def calibrate_novelty(self, X_cal, pct=5):
        """Novelty threshold = pct-th percentile of best-match similarity on held-out in-distribution cases."""
        sims = [self.retrieve(x)["best_similarity"] for x in X_cal]
        self.novelty_threshold = float(np.percentile(sims, pct))
        return self.novelty_threshold

    def retrieve(self, xi, k=3, steps=1):
        q = _l2n(xi)
        for _ in range(steps):
            scores = self.beta * (self.X @ q)
            a = np.exp(scores - scores.max())
            a /= a.sum()
            q = _l2n(a @ self.X)            # Hopfield update (retrieved pattern)
        sims = self.X @ _l2n(xi)            # cosine similarity of the query to every stored case
        top = np.argsort(-a)[:k]
        lse = np.log(np.exp(self.beta * sims - (self.beta * sims).max()).sum()) / self.beta + sims.max()
        energy = float(-lse + 0.5)          # unit-norm query -> 0.5*||xi||^2 = 0.5
        best = float(sims.max())
        thr = getattr(self, "novelty_threshold", None)
        return {
            "vote": a @ self.onehot,
            "top_k": [{"index": int(i), "label": int(self.y[i]), "weight": float(a[i]),
                       "similarity": float(sims[i]), **self.meta[i]} for i in top],
            "best_similarity": best,
            "energy": energy,
            "novel": (thr is not None and best < thr),
        }
