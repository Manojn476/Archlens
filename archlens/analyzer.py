"""Scans a project folder and builds its architecture graph.

1. Collect source files (skipping vendored / build folders).
2. Classify each file into a layer with the trained LayerModel.
3. Resolve imports between files (Python, JS/TS, Java/Kotlin, Go, C/C++, Ruby, PHP, Rust, Dart).
4. Group files into components (by folder) and boxes (component x layer).
5. Compute graph insights: cycles (Tarjan SCC), layer violations, hotspots, coupling metrics.
"""
import os
import posixpath
import re
import sys
import time
import traceback
from collections import Counter, defaultdict

import sysdesign
import techdb
from model import featurize

CODE_EXT = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".vue": "Vue", ".svelte": "Svelte", ".java": "Java",
    ".kt": "Kotlin", ".go": "Go", ".rb": "Ruby", ".php": "PHP", ".cs": "C#", ".c": "C", ".h": "C",
    ".cpp": "C++", ".cc": "C++", ".hpp": "C++", ".rs": "Rust", ".swift": "Swift", ".dart": "Dart",
    ".scala": "Scala", ".sql": "SQL",
}
SKIP_DIRS = {
    "node_modules", ".git", "venv", ".venv", "env", "__pycache__", "dist", "build", ".next", ".nuxt", "target",
    "vendor", "bin", "obj", ".idea", ".vscode", "coverage", ".pytest_cache", ".mypy_cache", "site-packages",
    ".gradle", "out", ".svelte-kit", ".turbo", ".cache", "bower_components", "Pods", ".dart_tool",
}
MAX_FILES = 4000
MAX_BYTES = 400_000
CORE_RANK = {"ui": 1, "api": 2, "service": 3, "data": 4}

JS_EXTS = ["", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".vue", ".svelte",
           "/index.ts", "/index.tsx", "/index.js", "/index.jsx"]

RE_PY = re.compile(r"^[ \t]*(?:from[ \t]+(\.*[\w\.]*)[ \t]+import[ \t]+(\([^)]*\)|[^\n#]+)|import[ \t]+([^\n#]+))", re.M)
RE_JS = re.compile(r"""(?:\bimport\s+(?:[\w*{}\s,$]+?\s+from\s+)?|\bexport\s+[\w*{}\s,$]+?\s+from\s+|\brequire\s*\(\s*|\bimport\s*\(\s*)['"]([^'"\n]+)['"]""")
RE_JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w\.]+?)(\.\*)?\s*;?\s*$", re.M)
RE_JAVA_PKG = re.compile(r"^\s*package\s+([\w\.]+)", re.M)
RE_GO_BLOCK = re.compile(r"\bimport\s*\(([^)]*)\)", re.S)
RE_GO_SINGLE = re.compile(r'\bimport\s+(?:[\w\.]+\s+)?"([^"]+)"')
RE_GO_STR = re.compile(r'"([^"]+)"')
RE_C = re.compile(r'#\s*include\s*"([^"]+)"')
RE_RB_REL = re.compile(r"""require_relative\s*\(?\s*['"]([^'"]+)['"]""")
RE_RB_REQ = re.compile(r"""^\s*require\s*\(?\s*['"]([^'"./][^'"]*)['"]""", re.M)
RE_PHP_REQ = re.compile(r"""(?:require|include)(?:_once)?\s*\(?\s*(?:__DIR__\s*\.\s*)?['"]([^'"]+)['"]""")
RE_PHP_USE = re.compile(r"^\s*use\s+([\w\\]+)", re.M)
RE_RS_MOD = re.compile(r"^\s*(?:pub\s+)?mod\s+(\w+)\s*;", re.M)
RE_RS_USE = re.compile(r"^\s*(?:pub\s+)?use\s+crate::([\w:]+)", re.M)
RE_RS_EXT = re.compile(r"^\s*(?:pub\s+)?use\s+(\w+)::", re.M)
RE_DART = re.compile(r"""^\s*import\s+['"]([^'"]+)['"]""", re.M)

PY_STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}

# non-code files worth keeping from an upload: they reveal the stack and infrastructure
MARKER_NAMES = {
    "Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml", "Jenkinsfile",
    "Procfile", "Chart.yaml", "vercel.json", "netlify.toml", "serverless.yml", "nginx.conf", ".gitlab-ci.yml",
    "schema.prisma", "fly.toml", "render.yaml", "render.yml", "wrangler.toml", "railway.json", "Caddyfile",
    # config templates: they name databases, brokers and service URLs (real .env files are never read)
    ".env.example", ".env.sample", ".env.template", ".env.dist", "application.yml", "application.yaml",
    "application.properties", "appsettings.json", "database.yml", "config.yml", "config.yaml", "settings.yml",
}


def wanted(rel):
    """Should this file be kept from an uploaded project? (mirrored in static/upload.js)"""
    parts = rel.replace("\\", "/").split("/")
    for d in parts[:-1]:
        if d in SKIP_DIRS or (d.startswith(".") and d != ".github"):
            return False
    name = parts[-1]
    ext = os.path.splitext(name)[1].lower()
    if ext in CODE_EXT:
        return not name.endswith((".min.js", ".d.ts"))
    if name in techdb.MANIFESTS or name in MARKER_NAMES or ext == ".tf":
        return True
    low = rel.lower()
    if ext == ".conf" and "nginx" in low:
        return True
    return ext in (".yml", ".yaml") and (low.startswith(".github/workflows/") or "k8s/" in low or "kubernetes/" in low)


def upload_rules():
    return {
        "codeExt": sorted(CODE_EXT), "skipDirs": sorted(SKIP_DIRS),
        "names": sorted(techdb.MANIFESTS | MARKER_NAMES), "maxBytes": MAX_BYTES, "maxFiles": MAX_FILES,
    }


def scan(root):
    files, others, truncated = [], [], False
    for dp, dns, fns in os.walk(root):
        rel_dir = os.path.relpath(dp, root).replace("\\", "/")
        rel_dir = "" if rel_dir == "." else rel_dir + "/"
        keep = []
        for d in sorted(dns):
            if d in SKIP_DIRS:
                continue
            if d.startswith(".") and d != ".github":
                continue
            keep.append(d)
        dns[:] = keep
        in_dot = rel_dir.startswith(".github/")
        for fn in sorted(fns):
            rel = rel_dir + fn
            ext = os.path.splitext(fn)[1].lower()
            if in_dot or ext not in CODE_EXT or fn.endswith((".min.js", ".d.ts")):
                if len(others) < 20000:
                    others.append(rel)
                continue
            try:
                if os.path.getsize(os.path.join(dp, fn)) > MAX_BYTES:
                    continue
            except OSError:
                continue
            if len(files) >= MAX_FILES:
                truncated = True
                continue
            files.append(rel)
    return files, others, truncated


def read(root, rel):
    try:
        with open(os.path.join(root, rel), encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


class Resolver:
    """Turns import statements into edges between project files, or external package names."""

    def __init__(self, root, files, contents):
        self.root = root
        self.files = set(files)
        self.by_dir = defaultdict(list)
        for f in files:
            self.by_dir[posixpath.dirname(f)].append(f)
        self.by_base = defaultdict(list)
        for f in files:
            self.by_base[posixpath.basename(f)].append(f)
        self.top_dirs = {f.split("/")[0] for f in files if "/" in f}
        # Python: dotted module name -> file, preferring the longest (most specific) path
        self.pymods = {}
        rank = {}
        for f in files:
            if not f.endswith(".py"):
                continue
            parts = f[:-3].split("/")
            if parts[-1] == "__init__":
                parts = parts[:-1]
            for k in range(len(parts)):
                key = ".".join(parts[k:])
                if key and (key not in rank or k < rank[key]):
                    rank[key] = k
                    self.pymods[key] = f
        # Java / Kotlin: fully qualified class name -> file; package -> files
        self.classes, self.packages = {}, defaultdict(list)
        for f in files:
            if f.endswith((".java", ".kt")):
                m = RE_JAVA_PKG.search(contents[f][:4000])
                if m:
                    cls = posixpath.splitext(posixpath.basename(f))[0]
                    self.classes[m.group(1) + "." + cls] = f
                    self.packages[m.group(1)].append(f)
        # Go: module path from go.mod
        self.go_modules = []
        for dp in {""} | {posixpath.dirname(f) for f in files if f.endswith(".go")}:
            gomod = os.path.join(root, dp, "go.mod")
            if os.path.isfile(gomod):
                m = re.search(r"^module\s+(\S+)", read(root, posixpath.join(dp, "go.mod")), re.M)
                if m:
                    self.go_modules.append((m.group(1), dp))
        self.php_files = [f for f in files if f.endswith(".php")]

    def _first(self, cands):
        for c in cands:
            c = posixpath.normpath(c)
            if c in self.files:
                return c
        return None

    def resolve(self, f, text):
        ext = posixpath.splitext(f)[1].lower()
        deps, exts = set(), set()
        try:
            if ext == ".py":
                self._py(f, text, deps, exts)
            elif ext in (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".vue", ".svelte"):
                self._js(f, text, deps, exts)
            elif ext in (".java", ".kt", ".scala"):
                self._java(f, text, deps, exts)
            elif ext == ".go":
                self._go(f, text, deps, exts)
            elif ext in (".c", ".h", ".cpp", ".cc", ".hpp"):
                for inc in RE_C.findall(text):
                    hit = self._first([posixpath.join(posixpath.dirname(f), inc), inc])
                    if not hit and len(self.by_base.get(posixpath.basename(inc), [])) == 1:
                        hit = self.by_base[posixpath.basename(inc)][0]
                    if hit:
                        deps.add(hit)
            elif ext == ".rb":
                for r in RE_RB_REL.findall(text):
                    base = posixpath.join(posixpath.dirname(f), r)
                    hit = self._first([base, base + ".rb"])
                    if hit:
                        deps.add(hit)
                exts.update(r.split("/")[0] for r in RE_RB_REQ.findall(text))
            elif ext == ".php":
                self._php(f, text, deps, exts)
            elif ext == ".rs":
                self._rs(f, text, deps, exts)
            elif ext == ".dart":
                for r in RE_DART.findall(text):
                    if r.startswith("dart:"):
                        continue
                    if r.startswith("package:"):
                        exts.add(r[8:].split("/")[0])
                        hit = self._first(["lib/" + "/".join(r[8:].split("/")[1:])])
                    else:
                        hit = self._first([posixpath.join(posixpath.dirname(f), r)])
                    if hit:
                        deps.add(hit)
        except re.error:
            pass
        deps.discard(f)
        return deps, exts

    def _py(self, f, text, deps, exts):
        here = posixpath.dirname(f)
        for m in RE_PY.finditer(text):
            if m.group(3):  # import a.b, c as d
                for mod in m.group(3).split(","):
                    mod = mod.strip().split(" as ")[0].strip()
                    if not mod or not re.match(r"^[\w\.]+$", mod):
                        continue
                    hit = self.pymods.get(mod)
                    if hit:
                        deps.add(hit)
                    elif mod.split(".")[0] not in PY_STDLIB:
                        exts.add(mod.split(".")[0])
                continue
            mod = m.group(1)
            names = [n.strip().split(" as ")[0].strip() for n in m.group(2).strip("() \t").replace("\n", ",").split(",")]
            names = [n for n in names if re.match(r"^\w+$", n)]
            if mod.startswith("."):
                dots = len(mod) - len(mod.lstrip("."))
                base = here.split("/") if here else []
                if dots > 1:
                    base = base[: len(base) - (dots - 1)]
                rest = mod.lstrip(".")
                parts = base + (rest.split(".") if rest else [])
                found = False
                for nm in names:
                    p = "/".join(parts + [nm])
                    hit = self._first([p + ".py", p + "/__init__.py"])
                    if hit:
                        deps.add(hit)
                        found = True
                if not found:
                    p = "/".join(parts)
                    hit = self._first([p + ".py", p + "/__init__.py"])
                    if hit:
                        deps.add(hit)
                continue
            found = False
            for nm in names:
                hit = self.pymods.get(mod + "." + nm)
                if hit:
                    deps.add(hit)
                    found = True
            if not found:
                hit = self.pymods.get(mod)
                if hit:
                    deps.add(hit)
                elif mod.split(".")[0] not in PY_STDLIB:
                    exts.add(mod.split(".")[0])

    def _js(self, f, text, deps, exts):
        here = posixpath.dirname(f)
        for spec in RE_JS.findall(text):
            spec = spec.split("?")[0]
            if spec.startswith("."):
                bases = [posixpath.join(here, spec)]
            elif spec[:2] in ("@/", "~/"):
                bases = ["src/" + spec[2:], spec[2:]]
                bases += [d + "/src/" + spec[2:] for d in self.top_dirs]
            elif spec.startswith("/"):
                bases = [spec[1:]]
            elif spec.split("/")[0] in self.top_dirs or spec.startswith("src/"):
                bases = [spec, "src/" + spec]
            else:
                parts = spec.split("/")
                name = "/".join(parts[:2]) if spec.startswith("@") else parts[0]
                if not name.startswith("node:") and name not in ("fs", "path", "os", "http", "https", "url", "crypto", "events", "util", "stream", "child_process"):
                    exts.add(name)
                continue
            hit = self._first([b + e for b in bases for e in JS_EXTS])
            if hit:
                deps.add(hit)

    def _java(self, f, text, deps, exts):
        for name, star in RE_JAVA_IMPORT.findall(text):
            if star:
                deps.update(self.packages.get(name, [])[:6])
                if name not in self.packages and not name.startswith(("java.", "javax.", "kotlin.")):
                    exts.add(".".join(name.split(".")[:2]))
                continue
            hit = self.classes.get(name) or self.classes.get(name.rsplit(".", 1)[0])
            if hit:
                deps.add(hit)
            elif not name.startswith(("java.", "kotlin.")):
                exts.add(".".join(name.split(".")[:2]))

    def _go(self, f, text, deps, exts):
        specs = RE_GO_SINGLE.findall(text)
        for block in RE_GO_BLOCK.findall(text):
            specs += RE_GO_STR.findall(block)
        for spec in specs:
            local = False
            for mod, moddir in self.go_modules:
                if spec == mod or spec.startswith(mod + "/"):
                    d = posixpath.normpath(posixpath.join(moddir, spec[len(mod) + 1:])) if spec != mod else (moddir or ".")
                    d = "" if d == "." else d
                    tgt = [x for x in self.by_dir.get(d, []) if x.endswith(".go") and not x.endswith("_test.go")]
                    deps.update(tgt[:6])
                    local = True
                    break
            if not local and "." in spec.split("/")[0]:
                exts.add("/".join(spec.split("/")[:3]))

    def _php(self, f, text, deps, exts):
        here = posixpath.dirname(f)
        for r in RE_PHP_REQ.findall(text):
            hit = self._first([posixpath.join(here, r.lstrip("/")), r.lstrip("/")])
            if hit:
                deps.add(hit)
        for ns in RE_PHP_USE.findall(text):
            parts = ns.strip("\\").split("\\")
            if len(parts) < 2:
                continue
            suffix = ("/".join(parts[1:]) + ".php").lower()
            hit = next((p for p in self.php_files if p.lower().endswith(suffix)), None)
            if hit:
                deps.add(hit)
            else:
                exts.add(parts[0].lower())

    def _rs(self, f, text, deps, exts):
        here = posixpath.dirname(f)
        for m in RE_RS_MOD.findall(text):
            hit = self._first([posixpath.join(here, m + ".rs"), posixpath.join(here, m, "mod.rs")])
            if hit:
                deps.add(hit)
        crate_root = f.split("src/")[0] + "src" if "src/" in f else here
        for path in RE_RS_USE.findall(text):
            parts = [p for p in path.split("::") if p and p != "{"]
            for i in range(len(parts), 0, -1):
                base = posixpath.join(crate_root, *parts[:i])
                hit = self._first([base + ".rs", base + "/mod.rs"])
                if hit:
                    deps.add(hit)
                    break
        for name in RE_RS_EXT.findall(text):
            if name not in ("std", "core", "alloc", "self", "super", "crate"):
                exts.add(name)


def _tarjan(nodes, adj):
    index, low, on, stack, out = {}, {}, set(), [], []
    counter = [0]
    for start in nodes:
        if start in index:
            continue
        work = [(start, iter(adj.get(start, ())))]
        index[start] = low[start] = counter[0]
        counter[0] += 1
        stack.append(start)
        on.add(start)
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter[0]
                    counter[0] += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(adj.get(w, ()))))
                    advanced = True
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1:
                    out.append(sorted(comp))
    return out


def _components(files):
    """Group files by folder. Pick the folder depth that yields a readable number of groups."""
    dirs = [f.split("/")[:-1] for f in files]
    common = os.path.commonprefix(dirs) if dirs else []
    strip = len(common)

    def key(f, depth):
        parts = f.split("/")[strip:-1]
        return "/".join(parts[:depth]) or "(root)"

    # deepest folder level that still gives a readable number of groups
    limit = max(10, min(30, len(files) / 2))
    depth, prev = 1, 0
    for d in (1, 2, 3, 4):
        n = len({key(f, d) for f in files})
        if d > 1 and (n > limit or n == prev):
            break
        depth, prev = d, n
    prefix = "/".join(common)
    return {f: key(f, depth) for f in files}, prefix


def is_violation(src_layer, dst_layer):
    if src_layer in CORE_RANK and dst_layer in CORE_RANK:
        return CORE_RANK[src_layer] > CORE_RANK[dst_layer]
    return src_layer == "util" and dst_layer in CORE_RANK


def analyze(root, model):
    t0 = time.time()
    root = os.path.abspath(root)
    files, others, truncated = scan(root)
    contents = {f: read(root, f) for f in files}
    resolver = Resolver(root, files, contents)  # knows empty files too, so `import pkg` stays local
    empty = [f for f in files if not contents[f].strip()]  # e.g. empty __init__.py: no signal to classify
    files = [f for f in files if contents[f].strip()]
    keep = set(files)
    comp_of, comp_prefix = _components(files)

    nodes, edges, ext_counter = {}, set(), Counter()
    for f in files:
        text = contents[f]
        label, probs, why = model.predict(featurize(f, text))
        deps, exts = resolver.resolve(f, text)
        for d in deps:
            if d in keep:
                edges.add((f, d))
        ext_counter.update(exts)
        nodes[f] = {
            "id": f,
            "name": posixpath.basename(f),
            "lang": CODE_EXT.get(posixpath.splitext(f)[1].lower(), "Other"),
            "loc": sum(1 for line in text.splitlines() if line.strip()),
            "layer": label,
            "conf": round(probs[label], 3),
            "probs": {k: round(v, 3) for k, v in probs.items()},
            "why": why,
            "comp": comp_of[f],
            "externals": sorted(exts),
            "fanIn": 0,
            "fanOut": 0,
        }

    edge_list = []
    for s, t in sorted(edges):
        nodes[s]["fanOut"] += 1
        nodes[t]["fanIn"] += 1
        edge_list.append({"s": s, "t": t, "v": is_violation(nodes[s]["layer"], nodes[t]["layer"])})

    # boxes = component x layer
    boxes = {}
    for n in nodes.values():
        bid = n["layer"] + "|" + n["comp"]
        b = boxes.setdefault(bid, {"id": bid, "layer": n["layer"], "comp": n["comp"], "files": [], "loc": 0, "externals": Counter()})
        b["files"].append(n["id"])
        b["loc"] += n["loc"]
        b["externals"].update(n["externals"])
    for b in boxes.values():
        b["externals"] = dict(b["externals"])
    box_edges = Counter()
    box_viol = defaultdict(bool)
    for e in edge_list:
        a = nodes[e["s"]]["layer"] + "|" + nodes[e["s"]]["comp"]
        b = nodes[e["t"]]["layer"] + "|" + nodes[e["t"]]["comp"]
        if a != b:
            box_edges[(a, b)] += 1
            box_viol[(a, b)] |= e["v"]

    # component coupling (Robert C. Martin): Ca afferent, Ce efferent, instability Ce/(Ca+Ce)
    ca, ce = defaultdict(set), defaultdict(set)
    for e in edge_list:
        cs, ct = nodes[e["s"]]["comp"], nodes[e["t"]]["comp"]
        if cs != ct:
            ce[cs].add(ct)
            ca[ct].add(cs)
    comps = Counter(n["comp"] for n in nodes.values())
    coupling = []
    for c in sorted(comps):
        a, o = len(ca[c]), len(ce[c])
        coupling.append({"comp": c, "files": comps[c], "ca": a, "ce": o, "instability": round(o / (a + o), 2) if a + o else None})

    adj = defaultdict(list)
    for e in edge_list:
        adj[e["s"]].append(e["t"])
    cycles = _tarjan(sorted(nodes), adj)
    cycles.sort(key=len)

    layers = {}
    for n in nodes.values():
        L = layers.setdefault(n["layer"], {"files": 0, "loc": 0})
        L["files"] += 1
        L["loc"] += n["loc"]

    by_fan_in = sorted(nodes.values(), key=lambda n: (-n["fanIn"], n["id"]))
    by_fan_out = sorted(nodes.values(), key=lambda n: (-n["fanOut"], n["id"]))
    insights = {
        "cycles": cycles[:12],
        "cycleCount": len(cycles),
        "violations": [e for e in edge_list if e["v"]][:60],
        "violationCount": sum(1 for e in edge_list if e["v"]),
        "hotspots": [{"id": n["id"], "fanIn": n["fanIn"]} for n in by_fan_in[:8] if n["fanIn"] > 0],
        "hubs": [{"id": n["id"], "fanOut": n["fanOut"]} for n in by_fan_out[:8] if n["fanOut"] > 0],
        "orphans": [n["id"] for n in nodes.values() if not n["fanIn"] and not n["fanOut"] and n["layer"] not in ("test", "config")][:40],
        "lowConfidence": [n["id"] for n in sorted(nodes.values(), key=lambda n: n["conf"]) if n["conf"] < 0.6][:25],
        "largest": [{"id": n["id"], "loc": n["loc"]} for n in sorted(nodes.values(), key=lambda n: -n["loc"])[:8]],
        "coupling": coupling,
    }

    langs = Counter()
    for n in nodes.values():
        langs[n["lang"]] += n["loc"]

    name = os.path.basename(root.rstrip("\\/")) or root
    try:
        system = sysdesign.build(root, files, others, contents, nodes, edge_list, lambda rel: read(root, rel), name)
    except Exception as exc:  # arbitrary repositories: never lose the code view over the system view
        traceback.print_exc()
        system = {"error": f"{type(exc).__name__}: {exc}"}

    return {
        "project": {
            "name": name,
            "root": root,
            "files": len(nodes),
            "loc": sum(n["loc"] for n in nodes.values()),
            "edges": len(edge_list),
            "truncated": truncated,
            "emptyFiles": len(empty),
            "componentPrefix": comp_prefix,
            "languages": dict(langs.most_common()),
            "elapsedMs": int((time.time() - t0) * 1000),
            "avgConfidence": round(sum(n["conf"] for n in nodes.values()) / max(1, len(nodes)), 3),
        },
        "layers": layers,
        "nodes": list(nodes.values()),
        "edges": edge_list,
        "boxes": list(boxes.values()),
        "boxEdges": [{"s": a, "t": b, "n": c, "v": box_viol[(a, b)]} for (a, b), c in box_edges.items()],
        "externals": [{"name": k, "count": v, "tech": (techdb.lookup(k) or [None])[0]} for k, v in ext_counter.most_common(40)],
        "tech": techdb.detect(root, files + others, list(ext_counter)),
        "insights": insights,
        "system": system,
    }
