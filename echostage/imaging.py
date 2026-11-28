"""Scan-type aware image analysis.

Each modality has its own model. A CT model is never run on an ultrasound image (or the other way round):
the pictures look completely different, so the answer would be meaningless.

  CT scan     -> models/image_cnn.pt (Lokesh: fine-tuned EfficientNet-B0, flip TTA + Grad-CAM, weights-only load), else
                 frozen ResNet-50 + EfficientNet-B0 features -> SVM, trained by image_model.py on the
                 Kaggle hydatid-cyst CT set. Needs torch + torchvision and a model file in models/.
  Ultrasound  -> no labelled ultrasound images yet, so no model. The app stages from the written report.
  MRI         -> Lokesh trained one on 42 public MRI images (9 papers): 20% right on unseen papers (guessing 33%),
                 so it is NOT shipped; MRI is staged from the written report (CT/MRI wording in lexicon.py).
  Drop a model at models/us_image_svm.joblib or models/mri_image_svm.joblib (same format) and it is used automatically.

Everything heavy is imported lazily, so the app still runs on a server without torch.
"""
import io
import os

ROOT = os.path.join(os.path.dirname(__file__), "..")
MODALITIES = ("Ultrasound", "CT scan", "MRI")

# model files tried in order for each modality (first one that exists wins)
MODEL_FILES = {
    "CT scan": ["models/image_cnn.pt", "models/image_svm.joblib", "models/image_head.joblib", "echostage/models/image_svm.joblib"],
    "Ultrasound": ["models/us_image_svm.joblib"],
    "MRI": ["models/mri_image_svm.joblib"],
}
IMAGE_TYPES = ["png", "jpg", "jpeg", "bmp", "tif", "tiff"]
# Gharbi I-V -> WHO-IWGE. Assumed mapping for the Kaggle CT folders 1-5 (see NEXT_STEPS.md)
DEFAULT_CLASS_TO_WHO = {"1": "CE1", "2": "CE3a", "3": "CE2", "4": "CE4", "5": "CE5"}

# what to say about each modality in the result
MODALITY_NOTES = {
    "Ultrasound": "WHO-IWGE stages are defined on ultrasound, so the report is read against the standard criteria.",
    "CT scan": ("WHO-IWGE stages are defined on ultrasound. CT signs are mapped to the same stages, but fine detail "
                "(cyst wall, floating membranes, hydatid sand) shows less clearly on CT, so confirm the stage with "
                "ultrasound or MRI where possible. CT is better for calcification and for cysts outside the liver."),
    "MRI": ("WHO-IWGE stages are defined on ultrasound. MRI (especially T2-weighted) shows the cyst wall, detached "
            "membranes and daughter cysts better than CT, so MRI signs map well to the same stages. Calcification "
            "shows poorly on MRI; check CT or ultrasound for CE4/CE5."),
}
PLACEHOLDERS = {
    "Ultrasound": "e.g. Liver segment VI: 6 cm anechoic cyst with a floating detached membrane (water-lily sign), no daughter cysts...",
    "CT scan": "e.g. CECT abdomen: 7 cm hypodense cystic lesion in right lobe of liver with peripheral daughter cysts, "
               "no wall calcification, no enhancement...",
    "MRI": "e.g. MRI abdomen: 8 cm T2 hyperintense cyst in right lobe of liver with hypointense rim and multiple "
           "daughter cysts, no wall calcification...",
}


def image_types(modality):
    types = list(IMAGE_TYPES)
    if _has("pydicom"):
        types.append("dcm")
    return types


DICOM_MODALITY = {"CT": "CT scan", "MR": "MRI", "US": "Ultrasound"}


def dicom_modality(data, filename=""):
    """Scan type written inside a DICOM file (tag 0008,0060), mapped to our names, or None."""
    if not filename.lower().endswith(".dcm"):
        return None
    try:
        import pydicom
        ds = pydicom.dcmread(io.BytesIO(data), stop_before_pixels=True)
        return DICOM_MODALITY.get(str(getattr(ds, "Modality", "")).upper())
    except Exception:
        return None


def _has(mod):
    try:
        __import__(mod)
        return True
    except ImportError:
        return False


def find_model(modality):
    for rel in MODEL_FILES.get(modality, []):
        p = os.path.join(ROOT, rel)
        if os.path.exists(p):
            return p
    return None


def model_status(modality):
    """(ready: bool, message) - shown in the upload box before anything is uploaded."""
    if modality in ("Ultrasound", "MRI"):
        name = "ultrasound" if modality == "Ultrasound" else "MRI"
        if find_model(modality) and _has("torch"):
            return True, f"{modality} image model loaded (ResNet-50 + EfficientNet-B0 features, SVM, experimental)."
        if modality == "MRI":
            return False, ("MRI image model not used: tested on images from papers it had never seen, it was not better "
                           "than guessing (42 public MRI images). You can still upload the image to keep it with the case; "
                           "the stage comes from the written MRI report.")
        return False, (f"No {name} image model yet (the only labelled image set is CT). You can still upload the image "
                       "to keep it with the case; the stage comes from the written report.")
    if not _has("torch"):
        return False, "CT image model needs torch, which is not installed on this server. The stage comes from the written report."
    if not find_model(modality):
        return False, "CT image model file not found in models/. Run image_model.py first. The stage comes from the written report."
    if find_model(modality).endswith(".pt"):
        return True, "CT image model loaded (fine-tuned EfficientNet-B0, experimental)."
    return True, "CT image model loaded (ResNet-50 + EfficientNet-B0 features, SVM)."


def load_image(data, filename=""):
    """Bytes -> PIL RGB image. Handles DICOM for CT and MRI when pydicom is installed."""
    from PIL import Image
    if filename.lower().endswith(".dcm"):
        import numpy as np
        import pydicom
        ds = pydicom.dcmread(io.BytesIO(data))
        a = ds.pixel_array.astype("float32")
        a = (a - a.min()) / (a.max() - a.min() + 1e-9) * 255
        return Image.fromarray(a.astype("uint8")).convert("RGB")
    return Image.open(io.BytesIO(data)).convert("RGB")


_CACHE = {}


def _load_model(path):
    if path not in _CACHE:
        import joblib
        import torch
        from torchvision import models
        bundle = joblib.load(path)
        clf = bundle.get("svm") or bundle.get("clf") or bundle.get("model")
        nets = {}
        for name in bundle.get("backbones", ["resnet50", "effb0"]):
            if name == "resnet50":
                n = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2)
                n.fc = torch.nn.Identity()
            elif name == "effb0":
                n = models.efficientnet_b0(weights=models.EfficientNet_B0_Weights.IMAGENET1K_V1)
                n.classifier = torch.nn.Identity()
            else:
                raise ValueError(f"unknown backbone {name}")
            nets[name] = n.eval()
        _CACHE[path] = (bundle, clf, nets)
    return _CACHE[path]


IMAGENET_MEAN, IMAGENET_STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
PHASE_OF = {"CE1": "active", "CE2": "active", "CE3a": "transitional", "CE3b": "transitional", "CE4": "inactive", "CE5": "inactive"}


def _load_cnn(path):
    """Fine-tuned EfficientNet-B0 saved by Lokesh as {"state_dict", "meta"}. weights_only=True: tensors and plain
    values only, so loading the file can never run code."""
    if path not in _CACHE:
        import torch
        from torchvision import models
        ck = torch.load(path, map_location="cpu", weights_only=True)
        sd = ck["state_dict"] if "state_dict" in ck else ck
        meta = ck.get("meta", {}) if isinstance(ck, dict) else {}
        net = models.efficientnet_b0(weights=None)
        n_out = sd["classifier.1.weight"].shape[0]
        net.classifier[1] = torch.nn.Linear(net.classifier[1].in_features, n_out)
        net.load_state_dict(sd)
        _CACHE[path] = (meta, net.eval())
    return _CACHE[path]


def _pad_square(img):
    from PIL import Image
    w, h = img.size
    s = max(w, h)
    canvas = Image.new("RGB", (s, s), (0, 0, 0))
    canvas.paste(img, ((s - w) // 2, (s - h) // 2))
    return canvas


def _analyze_cnn(img, path):
    """Probabilities (with flip test-time augmentation, as in training) + a Grad-CAM heatmap as a PNG data URL."""
    import base64
    import numpy as np
    import torch
    import torch.nn.functional as F
    import torchvision.transforms as T
    from PIL import Image
    meta, net = _load_cnn(path)
    pre = meta.get("preprocess", {})
    sq = _pad_square(img.convert("RGB")) if pre.get("pad_square", True) else img.convert("RGB")
    sq = sq.resize((224, 224), Image.BILINEAR)
    x = T.Normalize(IMAGENET_MEAN, IMAGENET_STD)(T.ToTensor()(sq)).unsqueeze(0)

    acts = {}
    layer = net.features[-1]
    def keep(m, i, o):
        if not o.requires_grad:      # the flipped TTA pass runs under no_grad: keep the first pass for Grad-CAM
            return
        acts["a"] = o
        o.register_hook(lambda g: acts.__setitem__("g", g))
    h1 = layer.register_forward_hook(keep)
    try:
        logits = net(x)
        p = F.softmax(logits, 1)
        if pre.get("flip_tta", True):
            with torch.no_grad():
                p = (p + F.softmax(net(torch.flip(x, dims=[3])), 1)) / 2
        top = int(p.argmax(1))
        net.zero_grad()
        logits[0, top].backward()
        w = acts["g"].mean(dim=(2, 3), keepdim=True)
        cam = F.relu((w * acts["a"]).sum(1, keepdim=True))
        cam = F.interpolate(cam, size=(224, 224), mode="bilinear", align_corners=False)[0, 0].detach().numpy()
        cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-9)
    finally:
        h1.remove()
    base = np.asarray(sq).astype("float32")
    heat = np.stack([cam, cam * 0.55, np.zeros_like(cam)], -1) * 255          # warm overlay, no matplotlib needed
    blend = np.clip(base * (1 - 0.45 * cam[..., None]) + heat * 0.45 * cam[..., None] * 1.6, 0, 255).astype("uint8")
    buf = io.BytesIO()
    Image.fromarray(blend).save(buf, format="PNG")
    heatmap = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    probs_raw = p[0].detach().numpy()
    classes = [str(c) for c in meta.get("classes", range(len(probs_raw)))]
    mapping = meta.get("class_to_who") or DEFAULT_CLASS_TO_WHO
    probs = {}
    for c, pi in zip(classes, probs_raw):
        who = mapping.get(c, c)
        probs[who] = probs.get(who, 0.0) + float(pi)
    phase = {}
    for s, pi in probs.items():
        ph = PHASE_OF.get(s, "other")
        phase[ph] = phase.get(ph, 0.0) + pi
    return probs, heatmap, phase, meta


PHASE_LABELS = ("active", "transitional", "inactive")


def _svm_output(p, bundle, modality):
    """SVM probabilities -> result fields. A model trained on phases only (e.g. the MRI set: active / transitional /
    inactive) returns phase_only=True, so the app compares it with the report's phase, not its stage."""
    classes = [str(c) for c in bundle.get("classes", range(len(p)))]
    mapping = bundle.get("class_to_who") or (DEFAULT_CLASS_TO_WHO if modality == "CT scan" else {})
    probs = {}
    for c, pi in zip(classes, p):
        who = mapping.get(c, c)
        probs[who] = probs.get(who, 0.0) + float(pi)
    probs = dict(sorted(probs.items(), key=lambda kv: -kv[1]))
    res = {"ok": True, "probs": probs, "stage": max(probs, key=probs.get), "model_card": bundle.get("cv_card"),
           "model": "ResNet-50 + EfficientNet-B0 features, SVM"}
    if all(k in PHASE_LABELS for k in probs):
        res.update(phase_only=True, phase_probs=dict(probs))
    else:
        phase = {}
        for s, pi in probs.items():
            ph = PHASE_OF.get(s, "other")
            phase[ph] = phase.get(ph, 0.0) + pi
        res["phase_probs"] = phase
    return res


def analyze_image(img, modality):
    """Returns {"ok": bool, "message": str, "probs": {stage: p}, "stage": str|None, "modality": str}."""
    out = {"ok": False, "message": "", "probs": {}, "stage": None, "modality": modality}
    ready, msg = model_status(modality)
    if not ready:
        out["message"] = msg
        return out
    path = find_model(modality)
    if path.endswith(".pt"):
        try:
            probs, heatmap, phase, meta = _analyze_cnn(img, path)
            out.update(ok=True, probs=dict(sorted(probs.items(), key=lambda kv: -kv[1])), stage=max(probs, key=probs.get),
                       heatmap=heatmap, phase_probs=phase, model_card=meta.get("cv_card"), model="fine-tuned EfficientNet-B0",
                       message=msg)
        except Exception as e:  # never crash the app over the image add-on
            out["message"] = f"Image model could not run ({type(e).__name__}). The stage comes from the written report."
        return out
    try:
        import numpy as np
        import torch
        import torchvision.transforms as T
        bundle, clf, nets = _load_model(find_model(modality))
        tf = T.Compose([T.Grayscale(num_output_channels=3), T.Resize((224, 224)), T.ToTensor(),
                        T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
        x = tf(img).unsqueeze(0)
        with torch.no_grad():
            feats = [((n(x) + n(torch.flip(x, dims=[3]))) / 2).numpy() for n in nets.values()]  # flip TTA, as in training
        p = clf.predict_proba(np.hstack(feats))[0]
        out.update(_svm_output(p, bundle, modality), message=msg)
    except Exception as e:  # never crash the app over the image add-on
        out["message"] = f"Image model could not run ({type(e).__name__}). The stage comes from the written report."
    return out
