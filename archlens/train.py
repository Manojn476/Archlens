"""Train the layer classifier and write models/layer_model.json.

    python archlens/train.py

Training data = seed corpus (corpus.py) + your corrections (data/user_labels.jsonl).
Reports 5-fold cross-validation and a benchmark on a hand-labeled sample project
(examples/shopfront/labels.json) whose files are never used for training,
unless you correct them in the UI.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import corpus  # noqa: E402
from model import LABELS, LayerModel, classification_report, cross_validate, featurize  # noqa: E402

DATA = os.path.join(HERE, "data")
MODELS = os.path.join(HERE, "models")
MODEL_PATH = os.path.join(MODELS, "layer_model.json")
USER_PATH = os.path.join(DATA, "user_labels.jsonl")
SEED_PATH = os.path.join(DATA, "seed_corpus.jsonl")
BENCH_ROOT = os.path.normpath(os.path.join(HERE, "..", "examples", "shopfront"))
USER_WEIGHT = 5  # a correction counts as much as 5 seed examples


def load_user_labels():
    if not os.path.isfile(USER_PATH):
        return []
    latest = {}
    with open(USER_PATH, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if rec.get("label") in LABELS:
                latest[(rec.get("root", ""), rec["path"])] = rec  # last correction wins
    return list(latest.values())


def add_user_label(root, path, content, label):
    os.makedirs(DATA, exist_ok=True)
    rec = {"root": root, "path": path, "content": content[:8000], "label": label, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    with open(USER_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def benchmark(model):
    labels_file = os.path.join(BENCH_ROOT, "labels.json")
    if not os.path.isfile(labels_file):
        return None
    with open(labels_file, encoding="utf-8") as fh:
        truth = json.load(fh)
    y_true, y_pred, misses = [], [], []
    for rel, label in truth.items():
        full = os.path.join(BENCH_ROOT, rel)
        if not os.path.isfile(full):
            continue
        with open(full, encoding="utf-8", errors="ignore") as fh:
            pred, probs, _ = model.predict(featurize(rel, fh.read()))
        y_true.append(label)
        y_pred.append(pred)
        if pred != label:
            misses.append({"path": rel, "expected": label, "predicted": pred, "conf": round(probs[pred], 3)})
    rep = classification_report(y_true, y_pred)
    rep["misses"] = misses
    return rep


def train(verbose=True):
    t0 = time.time()
    seed = corpus.generate()
    os.makedirs(DATA, exist_ok=True)
    with open(SEED_PATH, "w", encoding="utf-8") as fh:
        for p, c, y in seed:
            fh.write(json.dumps({"path": p, "content": c, "label": y}) + "\n")
    user = load_user_labels()
    seed_samples = [(featurize(p, c), y) for p, c, y in seed]
    user_samples = [(featurize(r["path"], r["content"]), r["label"]) for r in user]

    temp_k, cv = cross_validate(seed_samples + user_samples)
    model = LayerModel().fit(seed_samples + user_samples * USER_WEIGHT)
    model.temp_k = temp_k
    bench = benchmark(model)
    model.meta = {
        "algorithm": "Multinomial Naive Bayes (Laplace alpha=0.3) + temperature calibration",
        "trainedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "seedSamples": len(seed_samples),
        "userSamples": len(user_samples),
        "userWeight": USER_WEIGHT,
        "vocabulary": len(model.vocab),
        "temperatureK": temp_k,
        "cv": cv,
        "benchmark": bench,
        "classSizes": model.class_sizes,
        "topFeatures": {l: model.top_features(l) for l in LABELS},
        "trainSeconds": round(time.time() - t0, 2),
    }
    os.makedirs(MODELS, exist_ok=True)
    model.save(MODEL_PATH)
    if verbose:
        print(f"Trained on {len(seed_samples)} seed + {len(user_samples)} user examples, vocabulary {len(model.vocab)}")
        print(f"5-fold CV accuracy {cv['accuracy']:.3f}, macro-F1 {cv['macro_f1']:.3f}, temperature k={temp_k}")
        if bench:
            print(f"Benchmark (examples/shopfront, {bench['n']} hand-labeled files): accuracy {bench['accuracy']:.3f}")
            for m in bench["misses"]:
                print(f"   miss: {m['path']}  expected {m['expected']}, got {m['predicted']} ({m['conf']})")
        print(f"Saved {MODEL_PATH} in {model.meta['trainSeconds']}s")
    return model


if __name__ == "__main__":
    train()
