"""Ever-learning scan memory: a Hopfield case memory of de-identified scan images, plus a classifier that
retrains itself as doctors confirm cases.

Safety rules, which are the whole point:
  1. It learns ONLY from clinician-confirmed cases (sign-off with a name). Never from its own predictions,
     because a model that learns from its own guesses reinforces its own mistakes.
  2. Only the scan image is kept, re-encoded from raw pixels: EXIF/DICOM tags, file name, report text,
     patient name, ID and age are all dropped. A random case ID replaces everything. (Text burned into the
     pixels by the scanner cannot be removed automatically, so the app asks the doctor to crop it out.)
  3. Every retrain is a candidate version. It replaces the active model only if it is not worse
     (cross-validated), and every version is kept so one click rolls back.
  4. Each scan type (Ultrasound / CT / MRI) has its own memory and its own classifier.

How it learns:
  - Hopfield memory: instant. A confirmed scan becomes a stored pattern the moment it is saved, so the
    very next similar scan retrieves it as a reference case (no training step needed).
  - Classifier: every RETRAIN_EVERY confirmed scans, a logistic regression is retrained on all stored
    embeddings. Before learning the new batch, we record how the current model did on it (an honest
    "unseen cases" score).

Embeddings: ResNet-50 + EfficientNet-B0 features when torch is installed ("deep"); otherwise simple
intensity / texture / shape features ("basic") so the memory still works on a CPU-only server.
"""
import hashlib
import json
import os
import uuid
from datetime import date

import joblib
import numpy as np

from .hopfield import HopfieldMemory

ROOT = os.path.join(os.path.dirname(__file__), "..", "memory_store")
RETRAIN_EVERY = 5          # retrain after this many new confirmed scans
MIN_PER_STAGE = 3          # need at least this many scans of a stage before the classifier uses it
MIN_STAGES = 2             # and at least this many different stages
TOLERANCE = 0.02           # a candidate may be at most this much worse than the active version
NOVELTY_PCT = 5            # novel = best match below the 5th percentile of how well stored scans match each other
MIN_FOR_NOVELTY = 8
THUMB = 192


def _slug(modality):
    return modality.lower().replace(" scan", "").replace(" ", "_")


# ---------------- de-identification ----------------
def deidentify(img):
    """Pixels only: a fresh grayscale image built from the raw pixel array, so no metadata survives."""
    from PIL import Image
    a = np.asarray(img.convert("L"), dtype=np.uint8)
    clean = Image.fromarray(a.copy())          # new object: no EXIF, ICC, DICOM tags or file name
    digest = hashlib.sha256(a.tobytes()).hexdigest()[:16]
    thumb = clean.copy()
    thumb.thumbnail((THUMB, THUMB))
    return clean, thumb, digest


# ---------------- embeddings ----------------
_DEEP = {}


def _deep_available():
    try:
        import torch  # noqa: F401
        import torchvision  # noqa: F401
        return True
    except ImportError:
        return False


def _deep_embed(img):
    import torch
    import torchvision.transforms as T
    from torchvision import models
    if not _DEEP:
        r = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2)
        r.fc = torch.nn.Identity()
        e = models.efficientnet_b0(weights=models.EfficientNet_B0_Weights.IMAGENET1K_V1)
        e.classifier = torch.nn.Identity()
        _DEEP["nets"] = [r.eval(), e.eval()]
        _DEEP["tf"] = T.Compose([T.Grayscale(num_output_channels=3), T.Resize((224, 224)), T.ToTensor(),
                                 T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
    x = _DEEP["tf"](img).unsqueeze(0)
    with torch.no_grad():
        return np.hstack([((n(x) + n(torch.flip(x, dims=[3]))) / 2).numpy()[0] for n in _DEEP["nets"]])


def _basic_embed(img):
    """CPU-only fallback: small grayscale layout + intensity histogram + edge-direction histogram.
    Much weaker than deep features, but enough to find look-alike scans."""
    from PIL import Image
    g = img.convert("L")
    w, h = g.size
    s = min(w, h)
    g = g.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
    small = np.asarray(g.resize((24, 24), Image.BILINEAR), dtype=float) / 255.0
    layout = (small - small.mean()) / (small.std() + 1e-6)
    a = np.asarray(g.resize((128, 128), Image.BILINEAR), dtype=float) / 255.0
    hist = np.histogram(a, bins=32, range=(0, 1))[0].astype(float)
    gy, gx = np.gradient(a)
    mag, ang = np.hypot(gx, gy), np.arctan2(gy, gx)
    ehist = np.histogram(ang, bins=16, range=(-np.pi, np.pi), weights=mag)[0]
    parts = [layout.ravel() / 24.0, hist / (hist.sum() + 1e-9), ehist / (ehist.sum() + 1e-9),
             [a.mean(), a.std(), mag.mean() * 10, (a < 0.15).mean(), (a > 0.85).mean()]]
    return np.hstack(parts)


def embed(img):
    if _deep_available():
        try:
            return _deep_embed(img), "deep"
        except Exception:
            pass
    return _basic_embed(img), "basic"


# ---------------- the store ----------------
class ScanMemory:
    def __init__(self, root=ROOT, keep_thumbnails=True):
        self.root = root
        self.keep_thumbnails = keep_thumbnails
        os.makedirs(root, exist_ok=True)

    # paths
    def _dir(self, modality):
        d = os.path.join(self.root, _slug(modality))
        os.makedirs(os.path.join(d, "thumbs"), exist_ok=True)
        return d

    def _patterns_path(self, modality, embedder):
        return os.path.join(self._dir(modality), f"patterns_{embedder}.npz")

    def _history_path(self, modality):
        return os.path.join(self._dir(modality), "history.json")

    # io
    def _load_patterns(self, modality, embedder):
        p = self._patterns_path(modality, embedder)
        if not os.path.exists(p):
            return np.zeros((0, 0)), [], []
        z = np.load(p, allow_pickle=False)
        return z["X"], [str(v) for v in z["y"]], [str(v) for v in z["ids"]]

    def _save_patterns(self, modality, embedder, X, y, ids):
        np.savez_compressed(self._patterns_path(modality, embedder), X=X, y=np.array(y), ids=np.array(ids))

    def history(self, modality):
        p = self._history_path(modality)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        return {"versions": [], "active": None, "events": [], "since_retrain": 0, "hashes": []}

    def _save_history(self, modality, h):
        with open(self._history_path(modality), "w", encoding="utf-8") as f:
            json.dump(h, f, indent=1)

    # ---------- learn ----------
    def add(self, img, modality, stage, clinician, decision="Accept"):
        """Store a clinician-confirmed scan. Returns a dict describing what happened."""
        if not clinician or not str(clinician).strip():
            return {"added": False, "message": "Not stored: a clinician name or ID is required to teach the memory."}
        clean, thumb, digest = deidentify(img)
        h = self.history(modality)
        if digest in h["hashes"]:
            return {"added": False, "message": "This exact scan is already in the memory, so it was not added twice."}
        vec, embedder = embed(clean)
        X, y, ids = self._load_patterns(modality, embedder)
        cid = uuid.uuid4().hex[:8]
        X = vec[None, :] if X.size == 0 else np.vstack([X, vec])
        y.append(stage)
        ids.append(cid)
        self._save_patterns(modality, embedder, X, y, ids)
        if self.keep_thumbnails:
            thumb.save(os.path.join(self._dir(modality), "thumbs", f"{cid}.png"))
        h["hashes"].append(digest)
        h["since_retrain"] += 1
        h["events"].append({"date": date.today().isoformat(), "event": "added", "case": cid, "stage": stage,
                            "decision": decision, "clinician": str(clinician).strip()[:40], "embedder": embedder})
        self._save_history(modality, h)
        out = {"added": True, "case_id": cid, "n": len(y), "embedder": embedder,
               "message": f"Stored as case {cid}. The {modality} memory now has {len(y)} confirmed scans."}
        if h["since_retrain"] >= RETRAIN_EVERY:
            out["retrain"] = self.retrain(modality, embedder)
        return out

    def retrain(self, modality, embedder=None):
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import StratifiedKFold, cross_val_score
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        embedder = embedder or ("deep" if _deep_available() else "basic")
        X, y, _ = self._load_patterns(modality, embedder)
        h = self.history(modality)
        y = np.array(y)
        stages, counts = np.unique(y, return_counts=True) if len(y) else ([], [])
        keep = [s for s, c in zip(stages, counts) if c >= MIN_PER_STAGE]
        if len(keep) < MIN_STAGES:
            msg = (f"Not retrained yet: needs {MIN_PER_STAGE}+ confirmed scans for at least {MIN_STAGES} stages "
                   f"(now: {dict(zip(map(str, stages), map(int, counts)))}).")
            h["events"].append({"date": date.today().isoformat(), "event": "retrain_skipped", "why": msg})
            self._save_history(modality, h)
            return {"accepted": False, "message": msg}
        mask = np.isin(y, keep)
        Xk, yk = X[mask], y[mask]

        # honest check first: how did the ACTIVE model do on the scans it has not learned yet?
        fresh = None
        active = self.active_model(modality, embedder)
        if active is not None and h["since_retrain"] > 0:
            new_X, new_y = X[-h["since_retrain"]:], y[-h["since_retrain"]:]
            known = np.isin(new_y, active["classes"])
            if known.any():
                fresh = float((active["clf"].predict(new_X[known]) == new_y[known]).mean())

        k = int(min(5, min(np.unique(yk, return_counts=True)[1])))
        clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=0.5, class_weight="balanced"))
        cv = float(cross_val_score(clf, Xk, yk, cv=StratifiedKFold(k, shuffle=True, random_state=0)).mean())
        clf.fit(Xk, yk)
        chance = 1.0 / len(keep)
        prev = next((v for v in h["versions"] if v["version"] == h["active"]), None)
        if prev is None:
            ok, why = cv > chance + 0.10, f"first version needs CV accuracy above chance ({chance:.0%}) + 10 points"
        else:
            ok, why = cv >= prev["cv_acc"] - TOLERANCE, f"must not be worse than v{prev['version']} ({prev['cv_acc']:.0%})"
        ver = (max([v["version"] for v in h["versions"]]) + 1) if h["versions"] else 1
        path = os.path.join(self._dir(modality), f"classifier_v{ver}.joblib")
        joblib.dump({"clf": clf, "classes": list(map(str, clf.classes_)), "embedder": embedder}, path)
        rec = {"version": ver, "date": date.today().isoformat(), "n_cases": int(len(yk)), "stages": list(map(str, keep)),
               "cv_acc": cv, "fresh_acc_before": fresh, "accepted": bool(ok), "embedder": embedder}
        h["versions"].append(rec)
        if ok:
            h["active"] = ver
        h["since_retrain"] = 0
        h["events"].append({"date": rec["date"], "event": "retrain", **rec})
        self._save_history(modality, h)
        verdict = f"v{ver} {'accepted' if ok else 'rejected, kept the previous version'} ({why}). " \
                  f"Cross-validated accuracy {cv:.0%} on {len(yk)} scans"
        if fresh is not None:
            verdict += f"; the old model got {fresh:.0%} of the newest scans right before learning them"
        return {"accepted": ok, "version": ver, "cv_acc": cv, "fresh_acc": fresh, "message": verdict + "."}

    def rollback(self, modality):
        h = self.history(modality)
        accepted = [v["version"] for v in h["versions"] if v["accepted"] and v["version"] != h["active"]
                    and (h["active"] is None or v["version"] < h["active"])]
        if not accepted:
            return "Nothing to roll back to."
        old = h["active"]
        h["active"] = max(accepted)
        h["events"].append({"date": date.today().isoformat(), "event": "rollback", "from": old, "to": h["active"]})
        self._save_history(modality, h)
        return f"Rolled back from v{old} to v{h['active']}."

    def active_model(self, modality, embedder=None):
        h = self.history(modality)
        if h["active"] is None:
            return None
        p = os.path.join(self._dir(modality), f"classifier_v{h['active']}.joblib")
        if not os.path.exists(p):
            return None
        m = joblib.load(p)
        if embedder and m["embedder"] != embedder:
            return None
        return m

    # ---------- use ----------
    def query(self, img, modality, k=3):
        clean, _, digest = deidentify(img)
        vec, embedder = embed(clean)
        X, y, ids = self._load_patterns(modality, embedder)
        out = {"n": len(y), "embedder": embedder, "top_k": [], "vote": {}, "novel": None, "best_similarity": None,
               "prediction": None, "already_stored": digest in self.history(modality)["hashes"]}
        if len(y) >= 1:
            stages = sorted(set(y))
            yi = np.array([stages.index(s) for s in y])
            # standardise against the memory itself, so similarity reflects real differences between scans
            mu = X.mean(0)
            sd = X.std(0) if len(y) > 1 else np.ones(X.shape[1])
            sd = np.where(sd < 1e-6, 1.0, sd)
            Xs, vs = (X - mu) / sd, (vec - mu) / sd
            mem = HopfieldMemory(beta=12.0, n_classes=len(stages)).store(Xs, yi, meta=[{"case_id": c} for c in ids])
            if len(y) >= MIN_FOR_NOVELTY:
                Xn = Xs / np.maximum(np.linalg.norm(Xs, axis=1, keepdims=True), 1e-9)
                S = Xn @ Xn.T
                np.fill_diagonal(S, -1)
                mem.novelty_threshold = float(np.percentile(S.max(1), NOVELTY_PCT))
            r = mem.retrieve(vs, k=min(k, len(y)))
            out["vote"] = {s: float(p) for s, p in sorted(zip(stages, r["vote"]), key=lambda t: -t[1])}
            out["best_similarity"] = r["best_similarity"]
            out["novel"] = r["novel"] if len(y) >= MIN_FOR_NOVELTY else None
            thumbs = os.path.join(self._dir(modality), "thumbs")
            out["top_k"] = [{"case_id": t["case_id"], "stage": stages[t["label"]], "similarity": t["similarity"],
                             "thumb": os.path.join(thumbs, f"{t['case_id']}.png")} for t in r["top_k"]]
        m = self.active_model(modality, embedder)
        if m is not None:
            p = m["clf"].predict_proba(vec[None, :])[0]
            h = self.history(modality)
            v = next(v for v in h["versions"] if v["version"] == h["active"])
            out["prediction"] = {"probs": {c: float(pi) for c, pi in sorted(zip(m["classes"], p), key=lambda t: -t[1])},
                                 "version": h["active"], "cv_acc": v["cv_acc"], "n_cases": v["n_cases"]}
        return out

    def stats(self):
        rows = []
        for mod in ("Ultrasound", "CT scan", "MRI"):
            h = self.history(mod)
            n = sum(1 for e in h["events"] if e["event"] == "added")
            by = {}
            for e in h["events"]:
                if e["event"] == "added":
                    by[e["stage"]] = by.get(e["stage"], 0) + 1
            act = next((v for v in h["versions"] if v["version"] == h["active"]), None)
            rows.append({"Scan": mod, "Confirmed scans": n,
                         "By stage": ", ".join(f"{s}: {c}" for s, c in sorted(by.items())) or "-",
                         "Active model": f"v{act['version']} ({act['cv_acc']:.0%} CV)" if act else "not trained yet",
                         "Next retrain in": f"{max(0, RETRAIN_EVERY - h['since_retrain'])} scans"})
        return rows
