"""Train the MRI image model for EchinoAI (Lokesh).

Makes models/mri_image_svm.joblib in exactly the format echostage/imaging.py loads, using exactly the same
image preprocessing as the app (grayscale -> 3 channels, 224 x 224, ImageNet normalisation, frozen ResNet-50 +
EfficientNet-B0 features with horizontal-flip averaging, then StandardScaler + RBF SVM).

Usage (Windows PowerShell, from the EchinoAI folder):
    python tools/train_mri_model.py --data "C:\\path\\to\\MRI"            # one subfolder per class
    python tools/train_mri_model.py --data "C:\\path\\to\\MRI" --groups mri_groups.csv   # stricter: group by source paper
    python tools/train_mri_model.py --selftest                           # checks the script without torch or images

Folder names = labels. Either the 3 phases (active / transitional / inactive) or WHO stages (CE1 ... CE5, CL).
Put ONLY the original images in the folders, never augmented copies (augmenting before the split is what gives
papers 99-100%). The script still finds near-duplicates itself and keeps them on the same side of every split.

Outputs (in --out, default models/):
    mri_image_svm.joblib       the model the app loads (keys: svm, classes, class_to_who, backbones, cv_card)
    mri_image_cv_results.json  all numbers (send this with the model)
    mri_features.npz           cached features (lets you re-run the CV in seconds with --reuse)
"""
import argparse
import csv
import glob
import json
import os
import sys
import warnings

import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, recall_score
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".dcm")
PHASES = ["active", "transitional", "inactive"]
STAGES = ["CL", "CE1", "CE2", "CE3a", "CE3b", "CE4", "CE5"]
PHASE_OF = {"CE1": "active", "CE2": "active", "CE3a": "transitional", "CE3b": "transitional",
            "CE4": "inactive", "CE5": "inactive"}
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="sklearn")
C_SVM = 10.0          # same as the CT model; fixed, not tuned on the test folds (tuning on 42 images = cheating)
SEED_REPEATS = 10     # repeated CV: with ~42 images one split is very noisy


# ---------------------------------------------------------------- labels
def canonical_label(folder):
    """Folder name -> canonical label, or None if it is not a class folder."""
    f = folder.strip().lower().replace(" ", "").replace("_", "").replace("-", "")
    for ph in PHASES:
        if f == ph or f.startswith(ph):
            return ph
    for st in STAGES:
        if f == st.lower():
            return st
    return None


def list_images(root):
    paths, labels, skipped = [], [], []
    for d in sorted(os.listdir(root)):
        full = os.path.join(root, d)
        if not os.path.isdir(full):
            continue
        lab = canonical_label(d)
        if lab is None:
            skipped.append(d)
            continue
        for p in sorted(glob.glob(os.path.join(full, "**", "*"), recursive=True)):
            if p.lower().endswith(EXTS):
                paths.append(p)
                labels.append(lab)
    if skipped:
        print("WARNING: these folders are not a phase or WHO stage name and were skipped:", skipped)
    return paths, labels


# ---------------------------------------------------------------- features (same as echostage/imaging.py)
def load_image(path):
    from PIL import Image
    if path.lower().endswith(".dcm"):
        import pydicom
        a = pydicom.dcmread(path).pixel_array.astype("float32")
        a = (a - a.min()) / (a.max() - a.min() + 1e-9) * 255
        return Image.fromarray(a.astype("uint8")).convert("RGB")
    return Image.open(path).convert("RGB")


def extract_features(paths):
    import torch
    import torchvision.transforms as T
    from torchvision import models
    tf = T.Compose([T.Grayscale(num_output_channels=3), T.Resize((224, 224)), T.ToTensor(),
                    T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
    r = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2)
    r.fc = torch.nn.Identity()
    e = models.efficientnet_b0(weights=models.EfficientNet_B0_Weights.IMAGENET1K_V1)
    e.classifier = torch.nn.Identity()
    nets = {"resnet50": r.eval(), "effb0": e.eval()}          # order matters: the app stacks them in this order
    out = {k: [] for k in nets}
    with torch.no_grad():
        for i, p in enumerate(paths):
            x = tf(load_image(p)).unsqueeze(0)
            for k, n in nets.items():
                out[k].append(((n(x) + n(torch.flip(x, dims=[3]))) / 2).numpy()[0])
            print(f"  features {i + 1}/{len(paths)}", end="\r")
    print()
    return np.hstack([np.array(out["resnet50"]), np.array(out["effb0"])])


# ---------------------------------------------------------------- duplicate-safe groups
def duplicate_groups(X, thr):
    """Images whose features are almost identical (copies, crops, flips, augmented versions, the same figure
    reused in two papers) get the same group, so they can never sit on both sides of a split."""
    Z = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    S = Z @ Z.T
    n = len(X)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    pairs = []
    for i in range(n):
        for j in range(i + 1, n):
            if S[i, j] >= thr:
                pairs.append((i, j, float(S[i, j])))
                parent[find(i)] = find(j)
    roots = [find(i) for i in range(n)]
    ids = {r: k for k, r in enumerate(dict.fromkeys(roots))}
    return np.array([ids[r] for r in roots]), pairs


def groups_from_csv(path, paths):
    """CSV with columns filename,group (group = source paper or patient). Files not listed get their own group."""
    table = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            table[os.path.basename(row["filename"]).lower()] = row["group"].strip()
    g = [table.get(os.path.basename(p).lower(), f"_own_{i}") for i, p in enumerate(paths)]
    missing = sum(x.startswith("_own_") for x in g)
    if missing:
        print(f"WARNING: {missing} images are not in {path}; each gets its own group")
    return np.array(g)


def merge_groups(a, b):
    """Two images share a final group if they share a group in a OR in b."""
    n = len(a)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for g in (a, b):
        first = {}
        for i, x in enumerate(g):
            if x in first:
                parent[find(i)] = find(first[x])
            else:
                first[x] = i
    roots = [find(i) for i in range(n)]
    ids = {r: k for k, r in enumerate(dict.fromkeys(roots))}
    return np.array([ids[r] for r in roots])


# ---------------------------------------------------------------- honest cross-validation
def new_clf():
    return make_pipeline(StandardScaler(), SVC(C=C_SVM, kernel="rbf", probability=True, class_weight="balanced",
                                               random_state=0))


def cross_validate(X, y, groups, n_classes, repeats=SEED_REPEATS):
    counts = np.bincount(y, minlength=n_classes)
    n_groups = len(set(groups.tolist()))
    k = int(max(2, min(5, counts.min(), n_groups)))
    accs, f1s, yt, yp = [], [], [], []
    for rep in range(repeats):
        cv = StratifiedGroupKFold(n_splits=k, shuffle=True, random_state=rep)
        for tr, te in cv.split(X, y, groups):
            if len(set(y[tr])) < n_classes:     # a fold without one class cannot train a fair model
                continue
            clf = new_clf().fit(X[tr], y[tr])
            p = clf.predict(X[te])
            accs.append(accuracy_score(y[te], p))
            f1s.append(f1_score(y[te], p, average="macro", labels=list(range(n_classes)), zero_division=0))
            yt += y[te].tolist()
            yp += p.tolist()
    yt, yp = np.array(yt), np.array(yp)
    return {"k_folds": k, "repeats": repeats, "n_fold_runs": len(accs),
            "acc_mean": float(np.mean(accs)), "acc_std": float(np.std(accs)),
            "f1_mean": float(np.mean(f1s)), "f1_std": float(np.std(f1s)),
            "recall_per_class": recall_score(yt, yp, average=None, labels=list(range(n_classes)),
                                             zero_division=0).tolist(),
            "confusion": confusion_matrix(yt, yp, labels=list(range(n_classes))).tolist(),
            "_yt": yt, "_yp": yp}


def leaky_cv(X, y, repeats=SEED_REPEATS):
    """Image-level split that ignores duplicates: only to show how much leakage inflates the score."""
    k = int(max(2, min(5, np.bincount(y).min())))
    accs = []
    for rep in range(repeats):
        for tr, te in StratifiedKFold(n_splits=k, shuffle=True, random_state=rep).split(X, y):
            accs.append(accuracy_score(y[te], new_clf().fit(X[tr], y[tr]).predict(X[te])))
    return float(np.mean(accs)), float(np.std(accs))


# ---------------------------------------------------------------- main
def run(X, labels, paths, out_dir, dup_thr, csv_groups=None):
    classes = sorted(set(labels), key=lambda c: (PHASES + STAGES).index(c))
    mode = "phase" if all(c in PHASES for c in classes) else "stage"
    if mode == "stage" and any(c in PHASES for c in classes):
        sys.exit("ERROR: mix of phase folders and stage folders. Use one kind only.")
    y = np.array([classes.index(l) for l in labels])
    n_classes = len(classes)
    counts = {c: int((y == i).sum()) for i, c in enumerate(classes)}
    print(f"\nlabels: {mode}s, {len(y)} images: {counts}")
    if n_classes < 2:
        sys.exit("ERROR: need at least 2 class folders")
    if min(counts.values()) < 3:
        sys.exit("ERROR: every class needs at least 3 images")

    dup_g, pairs = duplicate_groups(X, dup_thr)
    print(f"near-duplicates (cosine >= {dup_thr}): {len(pairs)} pairs -> {len(set(dup_g.tolist()))} independent "
          f"groups out of {len(y)} images")
    for i, j, s in pairs[:15]:
        print(f"   {os.path.basename(paths[i])}  ~  {os.path.basename(paths[j])}   ({s:.3f})")
    if len(pairs) > 15:
        print(f"   ... {len(pairs) - 15} more")
    groups = dup_g if csv_groups is None else merge_groups(dup_g, csv_groups)
    split_name = "duplicate-safe" if csv_groups is None else "source-safe (groups CSV + duplicates)"

    safe = cross_validate(X, y, groups, n_classes)
    leak_m, leak_s = leaky_cv(X, y)
    majority = max(counts.values()) / len(y)

    # inactive vs not (the clinically useful split: watch-and-wait or treat)
    phase_of = (lambda c: c) if mode == "phase" else (lambda c: PHASE_OF.get(c, "other"))
    inact = np.array([phase_of(classes[i]) == "inactive" for i in range(n_classes)])
    iv = float(np.mean(inact[safe["_yt"]] == inact[safe["_yp"]])) if inact.any() else None

    unit = mode
    print("\n" + "=" * 72)
    print(f"MRI image model  ({len(y)} images, {n_classes} {unit}s, {split_name} {safe['k_folds']}-fold CV x "
          f"{safe['repeats']})")
    print("-" * 72)
    print(f"{'Split':38s}{'Accuracy':>16s}{'Macro-F1':>14s}")
    print(f"{'Image-level (leaky, papers do this)':38s}{leak_m:>9.1%} ± {leak_s:4.1%}{'':>14s}")
    print(f"{split_name + '  <- REPORT THIS':38s}{safe['acc_mean']:>9.1%} ± {safe['acc_std']:4.1%}"
          f"{safe['f1_mean']:>9.2f} ± {safe['f1_std']:.2f}")
    print(f"{'Always guess the commonest ' + unit:38s}{majority:>9.1%}{'':>7s}{1 / n_classes:>9.2f} (chance)")
    if iv is not None:
        print(f"{'Inactive vs not (watch or treat)':38s}{iv:>9.1%}")
    print("Recall per class: " + ", ".join(f"{c} {r:.0%}" for c, r in zip(classes, safe["recall_per_class"])))
    print("Confusion (rows = true, cols = predicted):", classes)
    for c, row in zip(classes, safe["confusion"]):
        print(f"   {c:13s}{row}")
    print("=" * 72)

    card = {"modality": "MRI", "unit": unit, "n_images": int(len(y)), "n_groups": int(len(set(groups.tolist()))),
            "classes": classes, "split": f"{split_name} StratifiedGroupKFold({safe['k_folds']}) x {safe['repeats']}",
            "patient_safe": {"acc": safe["acc_mean"], "acc_std": safe["acc_std"], "f1": safe["f1_mean"]},
            "image_level_leaky": {"acc": leak_m, "acc_std": leak_s},
            "baseline": majority, "inactive_vs_not": iv,
            "recall_per_class": dict(zip(classes, safe["recall_per_class"]))}
    os.makedirs(out_dir, exist_ok=True)
    final = new_clf().fit(X, y)
    import joblib
    bundle = {"svm": final, "classes": classes, "class_to_who": {c: c for c in classes},
              "backbones": ["resnet50", "effb0"], "cv_card": card}
    joblib.dump(bundle, os.path.join(out_dir, "mri_image_svm.joblib"))
    res = {k: v for k, v in safe.items() if not k.startswith("_")}
    res.update(card=card, counts=counts, duplicate_pairs=[[os.path.basename(paths[i]), os.path.basename(paths[j]), s]
                                                          for i, j, s in pairs],
               duplicate_threshold=dup_thr, files=[os.path.basename(p) for p in paths])
    json.dump(res, open(os.path.join(out_dir, "mri_image_cv_results.json"), "w"), indent=1)
    print(f"\nsaved {out_dir}/mri_image_svm.joblib and {out_dir}/mri_image_cv_results.json")
    return bundle, res


def selftest():
    """No torch, no images: fake features with built-in duplicates, checks grouping, CV and the saved bundle."""
    import tempfile
    rng = np.random.default_rng(0)
    labels, X, paths = [], [], []
    for ci, c in enumerate(PHASES):
        centre = rng.normal(0, 1, 3328) + ci * 0.8
        for i in range(14):
            v = centre + rng.normal(0, 3, 3328)
            X.append(v); labels.append(c); paths.append(f"{c}_{i}.png")
            if i < 2:   # two augmented copies per class -> must be grouped
                X.append(v + rng.normal(0, 0.05, 3328)); labels.append(c); paths.append(f"{c}_{i}_aug.png")
    out = tempfile.mkdtemp()
    bundle, res = run(np.array(X), labels, paths, out, dup_thr=0.97)
    assert res["card"]["n_groups"] == 42, res["card"]["n_groups"]
    assert set(bundle) == {"svm", "classes", "class_to_who", "backbones", "cv_card"}
    assert bundle["classes"] == PHASES and bundle["svm"].predict_proba(np.array(X[:1])).shape == (1, 3)
    print("\nSELFTEST OK (duplicates grouped, CV ran, bundle has the keys the app reads)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", help="folder with one subfolder per class")
    ap.add_argument("--out", default="models", help="where to save (default: models)")
    ap.add_argument("--dup", type=float, default=0.95, help="cosine similarity that counts as a duplicate (0.95)")
    ap.add_argument("--groups", help="optional CSV filename,group (source paper / patient) for a stricter split")
    ap.add_argument("--reuse", action="store_true", help="reuse features from <out>/mri_features.npz")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        sys.exit(0)
    if not a.data:
        ap.error("--data is required")
    paths, labels = list_images(a.data)
    if not paths:
        sys.exit(f"ERROR: no images found in class subfolders of {a.data}")
    cache = os.path.join(a.out, "mri_features.npz")
    if a.reuse and os.path.exists(cache) and list(np.load(cache)["files"]) == [os.path.basename(p) for p in paths]:
        X = np.load(cache)["X"]
        print("reusing cached features")
    else:
        print(f"extracting features for {len(paths)} images (first run downloads ImageNet weights) ...")
        X = extract_features(paths)
        os.makedirs(a.out, exist_ok=True)
        np.savez_compressed(cache, X=X, files=np.array([os.path.basename(p) for p in paths]))
    run(X, labels, paths, a.out, a.dup, groups_from_csv(a.groups, paths) if a.groups else None)
