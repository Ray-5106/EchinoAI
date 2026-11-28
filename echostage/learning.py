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

Runs forever on a Pi SD card: each scan memory is capped (SCAN_CAP) and consolidated like the report memory
(memory_care.py: duplicates merged with counts, easy scans erased oldest first and their thumbnails deleted, the
last MIN_PER_STAGE of every stage kept). New scans go to a small "pending" file (no full rewrite per scan),
stored as float32. Only the last KEEP_CLASSIFIERS classifier files are kept. Learning pauses when storage is low.
"""
import hashlib
import json
import os
import uuid
from datetime import date

import joblib
import numpy as np

from . import memory_care as mc
from .hopfield import HopfieldMemory

ROOT = os.path.join(os.path.dirname(__file__), "..", "memory_store")
RETRAIN_EVERY = 5          # retrain after this many new confirmed scans
MIN_PER_STAGE = 3          # need at least this many scans of a stage before the classifier uses it
MIN_STAGES = 2             # and at least this many different stages
TOLERANCE = 0.02           # a candidate may be at most this much worse than the active version
NOVELTY_PCT = 5            # novel = best match below the 5th percentile of how well stored scans match each other
MIN_FOR_NOVELTY = 8
THUMB = 192
SCAN_CAP = 2000            # per scan type: consolidated down to 90% of this when it goes over
PENDING_MAX = 50           # new scans collect in a small file; merged into the main file every 50
KEEP_CLASSIFIERS = 6
KEEP_EVENTS, KEEP_VERSION_RECORDS = 500, 200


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

    def _pending_path(self, modality, embedder):
        return os.path.join(self._dir(modality), f"pending_{embedder}.npz")

    def _hashes_path(self, modality):
        return os.path.join(self._dir(modality), "hashes.txt")

    # io
    @staticmethod
    def _read(p):
        if not os.path.exists(p):
            return np.zeros((0, 0), np.float32), [], [], np.zeros(0)
        z = np.load(p, allow_pickle=False)
        c = z["c"] if "c" in z.files else np.ones(len(z["y"]))
        return z["X"].astype(np.float32), [str(v) for v in z["y"]], [str(v) for v in z["ids"]], c.astype(float)

    @staticmethod
    def _write(p, X, y, ids, c):
        tmp = p + ".tmp.npz"
        np.savez_compressed(tmp, X=np.asarray(X, np.float32), y=np.array(y), ids=np.array(ids), c=np.asarray(c, float))
        os.replace(tmp, p)

    def _load_patterns(self, modality, embedder, with_counts=False):
        X, y, ids, c = self._read(self._patterns_path(modality, embedder))
        Xp, yp, idp, cp = self._read(self._pending_path(modality, embedder))
        if len(yp):
            X = Xp if X.size == 0 else np.vstack([X, Xp])
            y, ids, c = y + yp, ids + idp, np.concatenate([c, cp])
        return (X, y, ids, c) if with_counts else (X, y, ids)

    def _save_patterns(self, modality, embedder, X, y, ids, c=None):
        c = np.ones(len(y)) if c is None else c
        self._write(self._patterns_path(modality, embedder), X, y, ids, c)
        pp = self._pending_path(modality, embedder)
        if os.path.exists(pp):
            os.remove(pp)

    def _append_pattern(self, modality, embedder, vec, stage, cid):
        """Small write per scan: the pending file; merged into the main file every PENDING_MAX scans."""
        pp = self._pending_path(modality, embedder)
        Xp, yp, idp, cp = self._read(pp)
        Xp = vec[None, :].astype(np.float32) if Xp.size == 0 else np.vstack([Xp, vec.astype(np.float32)])
        yp.append(stage); idp.append(cid); cp = np.append(cp, 1.0)
        if len(yp) >= PENDING_MAX:
            X, y, ids, c = self._load_patterns(modality, embedder, with_counts=True)
            X = np.vstack([X, vec[None, :].astype(np.float32)]) if X.size else vec[None, :].astype(np.float32)
            self._save_patterns(modality, embedder, X, y + [stage], ids + [cid], np.append(c, 1.0))
        else:
            self._write(pp, Xp, yp, idp, cp)

    def hashes(self, modality):
        p = self._hashes_path(modality)
        if not os.path.exists(p):
            old = self.history(modality).get("hashes", [])          # migrate from older history files
            if old:
                with open(p, "w") as f:
                    f.write("\n".join(old) + "\n")
            return set(old)
        return set(open(p).read().split())

    def tidy(self, modality, embedder, force=False):
        """Keep the scan memory under SCAN_CAP (memory_care.consolidate) and delete thumbnails of erased scans."""
        X, y, ids, c = self._load_patterns(modality, embedder, with_counts=True)
        if len(y) <= SCAN_CAP and not force:
            return None
        mu, sd = X.mean(0), X.std(0)
        sd = np.where(sd < 1e-6, 1.0, sd)
        keep, cnt, rep = mc.consolidate((X - mu) / sd, np.array(y), c, None, None, cap=SCAN_CAP, beta=12.0,
                                        min_per_class=mc.MIN_PER_STAGE)
        if not rep.get("changed"):
            return rep
        kept = set(keep.tolist())
        thumbs = os.path.join(self._dir(modality), "thumbs")
        for i, cid in enumerate(ids):
            if i not in kept:
                t = os.path.join(thumbs, f"{cid}.png")
                if os.path.exists(t):
                    os.remove(t)
        self._save_patterns(modality, embedder, X[keep], [y[i] for i in keep], [ids[i] for i in keep], cnt)
        h = self.history(modality)
        rep["date"] = date.today().isoformat()
        h["last_cleanup"] = rep
        self._save_history(modality, h)
        return rep

    def history(self, modality):
        p = self._history_path(modality)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        return {"versions": [], "active": None, "events": [], "since_retrain": 0, "n_added": 0, "by_stage": {}}

    def _save_history(self, modality, h):
        if "n_added" not in h:                       # running totals survive trimming of the event list
            added = [e for e in h["events"] if e["event"] == "added"]
            h["n_added"] = len(added)
            h["by_stage"] = {}
            for e in added:
                h["by_stage"][e["stage"]] = h["by_stage"].get(e["stage"], 0) + 1
        h.pop("hashes", None)                        # moved to hashes.txt (append-only)
        h["events"] = h["events"][-KEEP_EVENTS:]
        if len(h["versions"]) > KEEP_VERSION_RECORDS:
            h["versions"] = [v for v in h["versions"] if v["version"] == h["active"] or v in h["versions"][-KEEP_VERSION_RECORDS:]]
        tmp = self._history_path(modality) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(h, f)
        os.replace(tmp, self._history_path(modality))

    # ---------- learn ----------
    def add(self, img, modality, stage, clinician, decision="Accept"):
        """Store a clinician-confirmed scan. Returns a dict describing what happened."""
        if not clinician or not str(clinician).strip():
            return {"added": False, "message": "Not stored: a clinician name or ID is required to teach the memory."}
        disk = mc.disk_status(self.root)
        if not disk["ok"]:
            return {"added": False, "message": disk["message"]}
        clean, thumb, digest = deidentify(img)
        h = self.history(modality)
        if digest in self.hashes(modality):
            return {"added": False, "message": "This exact scan is already in the memory, so it was not added twice."}
        vec, embedder = embed(clean)
        cid = uuid.uuid4().hex[:8]
        self._append_pattern(modality, embedder, vec, stage, cid)
        if self.keep_thumbnails:
            thumb.save(os.path.join(self._dir(modality), "thumbs", f"{cid}.png"))
        with open(self._hashes_path(modality), "a") as f:
            f.write(digest + "\n")
        cleanup = self.tidy(modality, embedder)
        h = self.history(modality)
        if "n_added" not in h:                       # older history file: count from its events first
            self._save_history(modality, h)
            h = self.history(modality)
        h["n_added"] = h.get("n_added", 0) + 1
        h.setdefault("by_stage", {})[stage] = h["by_stage"].get(stage, 0) + 1
        y = self._load_patterns(modality, embedder)[1]
        h["since_retrain"] += 1
        h["events"].append({"date": date.today().isoformat(), "event": "added", "case": cid, "stage": stage,
                            "decision": decision, "clinician": str(clinician).strip()[:40], "embedder": embedder})
        self._save_history(modality, h)
        out = {"added": True, "case_id": cid, "n": len(y), "embedder": embedder,
               "message": f"Stored as case {cid}. The {modality} memory now has {len(y)} reference scans"
                          f" (from {h['n_added']} confirmed)."}
        if cleanup and cleanup.get("changed"):
            out["cleanup"] = cleanup
        if h["since_retrain"] >= RETRAIN_EVERY:
            out["retrain"] = self.retrain(modality, embedder)
        return out

    def retrain(self, modality, embedder=None):
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import StratifiedKFold, cross_val_score
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        embedder = embedder or ("deep" if _deep_available() else "basic")
        X, y, _, cnt = self._load_patterns(modality, embedder, with_counts=True)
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
        Xk, yk, wk = X[mask], y[mask], cnt[mask]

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
        clf.fit(Xk, yk, logisticregression__sample_weight=wk)   # a merged scan counts as the scans it stands for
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
        keepv = sorted(v["version"] for v in h["versions"] if v["accepted"])[-KEEP_CLASSIFIERS:]
        for v in h["versions"]:
            fp = os.path.join(self._dir(modality), f"classifier_v{v['version']}.joblib")
            if v["version"] not in keepv and v["version"] != h["active"] and os.path.exists(fp):
                os.remove(fp)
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
                    and (h["active"] is None or v["version"] < h["active"])
                    and os.path.exists(os.path.join(self._dir(modality), f"classifier_v{v['version']}.joblib"))]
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
        X, y, ids, cnt = self._load_patterns(modality, embedder, with_counts=True)
        out = {"n": len(y), "embedder": embedder, "top_k": [], "vote": {}, "novel": None, "best_similarity": None,
               "prediction": None, "already_stored": digest in self.hashes(modality)}
        if len(y) >= 1:
            stages = sorted(set(y))
            yi = np.array([stages.index(s) for s in y])
            # standardise against the memory itself, so similarity reflects real differences between scans
            mu = X.mean(0)
            sd = X.std(0) if len(y) > 1 else np.ones(X.shape[1])
            sd = np.where(sd < 1e-6, 1.0, sd)
            Xs, vs = (X - mu) / sd, (vec - mu) / sd
            mem = HopfieldMemory(beta=12.0, n_classes=len(stages)).store(Xs, yi, meta=[{"case_id": c} for c in ids], count=cnt)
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
            if "n_added" in h:
                n, by = h["n_added"], dict(h.get("by_stage", {}))
            else:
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
