"""Split conformal prediction (LAC / APS-lite) + temperature scaling. Owner: Friend.

Gives a SET of stages that contains the true stage with probability >= 1 - alpha
(on data like the calibration set). Set size 1 = confident; bigger = uncertain.
"""
import numpy as np


def softmax(z, T=1.0):
    z = np.asarray(z, dtype=float) / T
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def fit_temperature(logits, y, grid=np.linspace(0.3, 5.0, 95)):
    """Pick temperature minimising NLL on calibration data."""
    best_T, best = 1.0, np.inf
    for T in grid:
        p = softmax(logits, T)
        nll = -np.mean(np.log(p[np.arange(len(y)), y] + 1e-12))
        if nll < best:
            best, best_T = nll, T
    return float(best_T)


class ConformalClassifier:
    def __init__(self, alpha=0.1):
        self.alpha = alpha
        self.qhat = None

    def fit(self, probs_cal, y_cal):
        probs_cal = np.asarray(probs_cal)
        n = len(y_cal)
        scores = 1.0 - probs_cal[np.arange(n), y_cal]
        level = min(1.0, np.ceil((n + 1) * (1 - self.alpha)) / n)
        self.qhat = float(np.quantile(scores, level, method="higher"))
        return self

    def raw_set(self, probs):
        """Conformal set with no fallback. An empty set means no stage is likely
        enough to clear the 90% threshold, i.e. the case could be any stage."""
        return np.atleast_2d(probs) >= (1.0 - self.qhat)

    def predict_set(self, probs):
        probs = np.atleast_2d(probs)
        sets = self.raw_set(probs)
        # never return an empty set: keep the argmax
        for i in range(len(sets)):
            if not sets[i].any():
                sets[i, probs[i].argmax()] = True
        return sets


def expected_calibration_error(probs, y, n_bins=10):
    probs = np.asarray(probs)
    conf = probs.max(axis=1)
    pred = probs.argmax(axis=1)
    acc = (pred == y).astype(float)
    bins = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            ece += m.mean() * abs(acc[m].mean() - conf[m].mean())
    return float(ece)
