"""Image module for the Kaggle hydatid-cyst CT dataset (kaggle.com/datasets/tahamu/hydatid-cyst).
Run on a Kaggle notebook with GPU (add the dataset as input). Owner: Friend.

Accuracy playbook (from PLAN.md), steps 1-2 implemented here:
  1. frozen ImageNet backbones (ResNet-50, EfficientNet-B0) -> pooled features
  2. concatenate -> standardise -> SVM (RBF), repeated stratified 5-fold CV  [Sci Rep 2025: SVM on deep features beat fine-tuning]
  + Hopfield case memory on the same features (retrieval + novelty), + Grad-CAM helper for the demo
Steps 3-6 (fine-tune, hierarchical, ensemble+TTA, conformal) build on the saved features.

!! FIRST: open the dataset folder and check what the 5 class folders are called and how they map to WHO stages.
!! If file names encode patient IDs, set GROUP_FROM_FILENAME so slices of one patient never span train/test.
"""
import os
import re
import glob
import json
import numpy as np
import torch
import torchvision.transforms as T
from torchvision import models
from PIL import Image
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import StratifiedKFold, StratifiedGroupKFold
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix, classification_report

DATA_DIR = "/kaggle/input/hydatid-cyst"          # adjust after looking at the input panel
OUT_DIR = "/kaggle/working"
CLASS_TO_WHO = None   # e.g. {"1": "CE1", "2": "CE2", "3": "CE3", "4": "CE4", "5": "CE5"} once you've checked the folders
GROUP_FROM_FILENAME = None  # e.g. lambda path: re.match(r"(\d+)_", os.path.basename(path)).group(1)
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")


def list_images(root):
    paths, labels = [], []
    for cls in sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))):
        for p in glob.glob(os.path.join(root, cls, "**", "*"), recursive=True):
            if p.lower().endswith(EXTS):
                paths.append(p)
                labels.append(cls)
    return paths, labels


def find_class_root(root):
    """Descend until we reach the folder whose subfolders are the classes."""
    while True:
        subs = [d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))]
        if len(subs) == 1:
            root = os.path.join(root, subs[0])
            continue
        return root


TF = T.Compose([T.Grayscale(num_output_channels=3), T.Resize((224, 224)), T.ToTensor(),
                T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])


def backbones():
    r = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2)
    r.fc = torch.nn.Identity()
    e = models.efficientnet_b0(weights=models.EfficientNet_B0_Weights.IMAGENET1K_V1)
    e.classifier = torch.nn.Identity()
    return {"resnet50": r.eval().to(DEVICE), "effb0": e.eval().to(DEVICE)}


@torch.no_grad()
def extract_features(paths, nets, bs=64, tta=True):
    feats = {k: [] for k in nets}
    for i in range(0, len(paths), bs):
        x = torch.stack([TF(Image.open(p).convert("RGB")) for p in paths[i:i + bs]]).to(DEVICE)
        for k, net in nets.items():
            f = net(x)
            if tta:                                   # test-time augmentation: horizontal flip
                f = (f + net(torch.flip(x, dims=[3]))) / 2
            feats[k].append(f.cpu().numpy())
        print(f"{min(i + bs, len(paths))}/{len(paths)}", end="\r")
    return {k: np.concatenate(v) for k, v in feats.items()}


def cv_svm(X, y, groups=None, n_rep=3, C=10.0):
    accs, f1s, all_true, all_pred = [], [], [], []
    for rep in range(n_rep):
        if groups is not None:
            cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=rep)
            splits = cv.split(X, y, groups)
        else:
            cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=rep)
            splits = cv.split(X, y)
        for tr, te in splits:
            clf = make_pipeline(StandardScaler(), SVC(C=C, kernel="rbf", probability=True, class_weight="balanced"))
            clf.fit(X[tr], y[tr])
            p = clf.predict(X[te])
            accs.append(accuracy_score(y[te], p))
            f1s.append(f1_score(y[te], p, average="macro"))
            all_true += list(y[te]); all_pred += list(p)
    return {"acc_mean": float(np.mean(accs)), "acc_std": float(np.std(accs)),
            "f1_mean": float(np.mean(f1s)), "f1_std": float(np.std(f1s)),
            "confusion": confusion_matrix(all_true, all_pred).tolist(),
            "report": classification_report(all_true, all_pred, output_dict=True)}


if __name__ == "__main__":
    root = find_class_root(DATA_DIR)
    paths, labels = list_images(root)
    classes = sorted(set(labels))
    print("class folders:", classes, "counts:", {c: labels.count(c) for c in classes})
    y = np.array([classes.index(l) for l in labels])
    groups = np.array([GROUP_FROM_FILENAME(p) for p in paths]) if GROUP_FROM_FILENAME else None
    if groups is None:
        print("WARNING: no patient grouping -> image-level split; scores may be optimistic (say so in the pitch)")

    nets = backbones()
    F = extract_features(paths, nets)
    np.savez_compressed(os.path.join(OUT_DIR, "features.npz"), y=y, paths=np.array(paths), classes=np.array(classes), **F)

    results = {}
    for name, X in [("resnet50", F["resnet50"]), ("effb0", F["effb0"]),
                    ("concat", np.hstack([F["resnet50"], F["effb0"]]))]:
        results[name] = cv_svm(X, y, groups)
        print(f"{name:9s} acc {results[name]['acc_mean']:.3f}±{results[name]['acc_std']:.3f}  "
              f"macroF1 {results[name]['f1_mean']:.3f}±{results[name]['f1_std']:.3f}")
    json.dump({k: {kk: vv for kk, vv in v.items() if kk != 'report'} for k, v in results.items()},
              open(os.path.join(OUT_DIR, "image_cv_results.json"), "w"), indent=1)

    # final model on all data for the app (+ Hopfield memory on the same features)
    Xc = np.hstack([F["resnet50"], F["effb0"]])
    final = make_pipeline(StandardScaler(), SVC(C=10.0, kernel="rbf", probability=True, class_weight="balanced")).fit(Xc, y)
    import joblib
    joblib.dump({"svm": final, "classes": classes, "class_to_who": CLASS_TO_WHO}, os.path.join(OUT_DIR, "image_svm.joblib"))
    print("saved features.npz, image_svm.joblib, image_cv_results.json -> download and put in echostage/models/")


# ---------------- Grad-CAM helper for the demo (ResNet-50) ----------------
def gradcam(image_path, target_class=None):
    """Returns a 224x224 heatmap in [0,1]. Fine-tune ResNet-50 first for meaningful maps (playbook step 3)."""
    net = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2).eval()
    acts, grads = {}, {}
    layer = net.layer4
    layer.register_forward_hook(lambda m, i, o: acts.__setitem__("a", o))
    layer.register_full_backward_hook(lambda m, gi, go: grads.__setitem__("g", go[0]))
    x = TF(Image.open(image_path).convert("RGB")).unsqueeze(0)
    out = net(x)
    c = target_class if target_class is not None else int(out.argmax())
    net.zero_grad(); out[0, c].backward()
    w = grads["g"].mean(dim=(2, 3), keepdim=True)
    cam = torch.relu((w * acts["a"]).sum(1)).squeeze().detach()
    cam = torch.nn.functional.interpolate(cam[None, None], size=(224, 224), mode="bilinear")[0, 0]
    return ((cam - cam.min()) / (cam.max() - cam.min() + 1e-9)).numpy()
