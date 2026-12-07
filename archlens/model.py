"""Layer classifier: a Multinomial Naive Bayes model trained on labeled source files.

No LLM is involved. Each file is turned into a bag of tokens taken from its
path (folders, file name, suffixes, extension) and from the identifiers in its
code. The model learns how often each token appears in each architectural
layer, then scores new files with Bayes' rule. Confidence is calibrated with a
temperature that is fitted on cross-validation hold-out predictions.
"""
import json
import math
import random
import re
from collections import Counter

LABELS = ["ui", "api", "service", "data", "util", "config", "test"]

_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
_IDENT = re.compile(r"@?[A-Za-z_][A-Za-z0-9_]{1,40}")
_STOP = set(
    "the and for with from this that self true false none null nil var let const def "
    "return import export if else elif in is not of to as new public private static void "
    "int str string bool function func class await async try catch except finally "
    # short tokens that mean different things in different code (cy = Cypress or a y coordinate)
    "it by cy on at of el fn ok up go do no or an be we my me ex el cb".split()
)
_TEMP_GRID = [0.0, 0.01, 0.02, 0.04, 0.07, 0.1, 0.15, 0.25, 0.4]


def words(text):
    """Split an identifier or path segment into lowercase words (camelCase, snake_case, kebab)."""
    out = []
    for chunk in re.split(r"[^A-Za-z0-9]+", text):
        for part in _CAMEL.findall(chunk):
            part = part.lower()
            if len(part) > 1 and not part.isdigit():
                out.append(part)
    return out


def featurize(path, content=""):
    """Bag of feature tokens for one file. Path tokens are weighted above code tokens."""
    path = path.replace("\\", "/").strip("/")
    segs = path.split("/")
    name = segs[-1]
    if "." in name:
        base, ext = name.rsplit(".", 1)
    else:
        base, ext = name, ""
    feats = []
    if ext:
        feats.append("ext:" + ext.lower())
    for d in segs[:-1]:
        for w in words(d):
            feats += ["d:" + w] * 2
    parts = base.split(".")
    for w in words(parts[0]):
        feats += ["f:" + w] * 3
    for p in parts[1:]:
        for w in words(p):
            feats += ["sfx:" + w] * 3
    if content:
        cnt = Counter()
        for tok in _IDENT.findall(content[:8000]):
            if tok.startswith("@"):
                cnt["@" + tok[1:].lower()] += 1
                continue
            for w in words(tok):
                if w not in _STOP:
                    cnt[w] += 1
        for w, c in cnt.most_common(40):
            feats += ["c:" + w] * min(c, 2)
    return feats


def pretty_feature(f):
    kind, _, val = f.partition(":")
    return {
        "ext": "extension ." + val,
        "d": "folder “" + val + "”",
        "f": "file name “" + val + "”",
        "sfx": "suffix ." + val,
        "c": "code uses “" + val + "”",
    }.get(kind, f)


class LayerModel:
    def __init__(self, alpha=0.3):
        self.alpha = alpha
        self.labels = list(LABELS)
        self.temp_k = 0.0
        self.logprior = {}
        self.logp = {}
        self.unseen = {}
        self.vocab = set()
        self.class_sizes = {}
        self.meta = {}

    # -- training ---------------------------------------------------------
    def fit(self, samples):
        """samples: list of (feature_list, label)."""
        cls = Counter()
        counts = {l: Counter() for l in self.labels}
        for feats, y in samples:
            cls[y] += 1
            counts[y].update(feats)
        n = sum(cls.values())
        vocab = set()
        for c in counts.values():
            vocab.update(c)
        V = max(1, len(vocab))
        K = len(self.labels)
        for l in self.labels:
            den = sum(counts[l].values()) + self.alpha * V
            self.logprior[l] = math.log((cls[l] + 1) / (n + K))
            self.logp[l] = {f: math.log((c + self.alpha) / den) for f, c in counts[l].items()}
            self.unseen[l] = math.log(self.alpha / den)
        self.vocab = vocab
        self.class_sizes = dict(cls)
        return self

    # -- inference --------------------------------------------------------
    def raw_scores(self, feats):
        fc = Counter(f for f in feats if f in self.vocab)
        n = sum(fc.values())
        scores = {}
        for l in self.labels:
            lp, un = self.logp[l], self.unseen[l]
            scores[l] = self.logprior[l] + sum(c * lp.get(f, un) for f, c in fc.items())
        return scores, n, fc

    def proba_from(self, scores, n, k=None):
        k = self.temp_k if k is None else k
        T = 1.0 + k * n
        m = max(scores.values())
        ex = {l: math.exp((v - m) / T) for l, v in scores.items()}
        z = sum(ex.values())
        return {l: ex[l] / z for l in self.labels}

    def predict(self, feats):
        scores, n, fc = self.raw_scores(feats)
        probs = self.proba_from(scores, n)
        label = max(probs, key=probs.get)
        return label, probs, self.explain(fc, label)

    def explain(self, fc, label, top=6):
        """Features that most favour `label` over its strongest rival layer."""
        contrib = []
        for f, c in fc.items():
            mine = self.logp[label].get(f, self.unseen[label])
            rival = max(self.logp[o].get(f, self.unseen[o]) for o in self.labels if o != label)
            delta = c * (mine - rival)
            if delta > 0:
                contrib.append((delta, f))
        contrib.sort(reverse=True)
        return [{"feature": pretty_feature(f), "weight": round(d, 2)} for d, f in contrib[:top]]

    def top_features(self, label, n=12):
        out = []
        for f, mine in self.logp[label].items():
            rival = max(self.logp[o].get(f, self.unseen[o]) for o in self.labels if o != label)
            # only features seen a few times, so a single stray token does not dominate
            if mine - self.unseen[label] > 1.5:
                out.append((mine - rival, f))
        out.sort(reverse=True)
        return [pretty_feature(f) for _, f in out[:n]]

    # -- persistence ------------------------------------------------------
    def to_dict(self):
        return {
            "alpha": self.alpha,
            "labels": self.labels,
            "temp_k": self.temp_k,
            "logprior": self.logprior,
            "unseen": self.unseen,
            "class_sizes": self.class_sizes,
            "logp": {l: {f: round(v, 4) for f, v in d.items()} for l, d in self.logp.items()},
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, d):
        m = cls(d["alpha"])
        m.labels = d["labels"]
        m.temp_k = d["temp_k"]
        m.logprior = d["logprior"]
        m.unseen = d["unseen"]
        m.class_sizes = d.get("class_sizes", {})
        m.logp = d["logp"]
        m.meta = d.get("meta", {})
        m.vocab = set()
        for v in m.logp.values():
            m.vocab.update(v)
        return m

    def save(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh)

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))


# -- evaluation -------------------------------------------------------------
def classification_report(y_true, y_pred, labels=LABELS):
    conf = {a: {b: 0 for b in labels} for a in labels}
    for t, p in zip(y_true, y_pred):
        conf[t][p] += 1
    per = {}
    for l in labels:
        tp = conf[l][l]
        fp = sum(conf[o][l] for o in labels if o != l)
        fn = sum(conf[l][o] for o in labels if o != l)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per[l] = {"precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3), "support": tp + fn}
    acc = sum(conf[l][l] for l in labels) / max(1, len(y_true))
    present = [l for l in labels if per[l]["support"]]
    macro = sum(per[l]["f1"] for l in present) / max(1, len(present))
    return {
        "accuracy": round(acc, 4),
        "macro_f1": round(macro, 4),
        "per_class": per,
        "confusion": [[conf[a][b] for b in labels] for a in labels],
        "n": len(y_true),
    }


def cross_validate(samples, k=5, seed=7, alpha=0.3):
    """k-fold CV. Returns (fitted temperature k, metrics on hold-out folds)."""
    idx = list(range(len(samples)))
    random.Random(seed).shuffle(idx)
    folds = [idx[i::k] for i in range(k)]
    holdout = []
    for i in range(k):
        test = set(folds[i])
        model = LayerModel(alpha).fit([samples[j] for j in idx if j not in test])
        for j in folds[i]:
            scores, n, _ = model.raw_scores(samples[j][0])
            holdout.append((scores, n, samples[j][1], model))

    def nll(tk):
        total = 0.0
        for scores, n, y, m in holdout:
            total -= math.log(max(1e-12, m.proba_from(scores, n, tk)[y]))
        return total / len(holdout)

    best_k = min(_TEMP_GRID, key=nll)
    y_true = [h[2] for h in holdout]
    y_pred = [max(h[0], key=h[0].get) for h in holdout]
    rep = classification_report(y_true, y_pred)
    rep["log_loss"] = round(nll(best_k), 4)
    return best_k, rep
