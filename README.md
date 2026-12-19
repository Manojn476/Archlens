# ArchLens

A local web interface that shows how a software project is put together, as a static layered diagram and as an animation. It uses a small trained statistical model and classic graph algorithms. No LLM is involved, and nothing leaves your machine.

## Run

Needs Python 3.10+. It uses only the standard library; nothing to install.

```powershell
python archlens\server.py --open
```

It prints the address to open. Load a project in any of these ways:

- **Upload folder**: pick a project folder in the browser's folder picker.
- **Upload ZIP**: upload a `.zip` of the project.
- **Drag and drop** a folder or `.zip` anywhere on the page.
- **Analyze path**: type a folder path on the machine running the server.

## Deploy on Render

The repo includes a `render.yaml` blueprint. In Render, choose **New → Blueprint** and pick this repository, or create a **Web Service** by hand with:

- Runtime: Python 3
- Build command: `pip install -r requirements.txt` (the file lists nothing; the app uses only the standard library)
- Start command: `python archlens/server.py`

Render serves the app over HTTPS at `https://<service-name>.onrender.com`; no port goes in the URL. On Render (or anywhere with `ARCHLENS_HOSTED=1`) the server listens on `0.0.0.0:$PORT` and runs in hosted mode:

- Visitors can only **upload** a folder or ZIP. **Analyze path** (which would read folders on the server) and **Retrain** (which would change the shared model for everyone) are hidden in the UI and refused by the server.
- Uploaded copies live on Render's temporary disk and are gone after a restart.

On other hosts, set `ARCHLENS_HOSTED=1` yourself.

Uploads are filtered in the browser before sending: only source files, manifests (package.json, requirements.txt …) and infrastructure files (Dockerfile, CI workflows …) are sent. `node_modules`, build output, hidden folders and files over 400 KB are skipped. The server keeps a temporary copy in `archlens/uploads/` so that corrections and re-analysis work; only the 8 most recent uploads are kept. ZIP entries that try to escape the upload folder are rejected.

## What you get

| Tab | What it shows |
|---|---|
| **Diagram** | Layered architecture (Config → UI → API → Business logic → Data → Utilities → Tests). Boxes are components (folders) inside a layer; arrows are aggregated imports; red dashed arrows point up the stack. Hover to focus, click for details, export as SVG or PNG. |
| **Animated** | The architecture assembles layer by layer, then particles flow along every import (caller → dependency). **Trace flow** follows the dependencies hop by hop from the selected file, or from the main entry point. Pan, zoom, speed control. |
| **Insights** | Tech stack, dependency cycles, layer violations, hotspots, coupling/instability per component, isolated files, files the model is unsure about. |
| **Model** | Cross-validation accuracy, per-layer precision/recall/F1, confusion matrix, benchmark on a hand-labeled project, the strongest learned signals per layer. |

## How it works

1. **Scan** source files (Python, JS/TS, Vue, Svelte, Java, Kotlin, Go, C/C++, C#, Ruby, PHP, Rust, Swift, Dart, Scala, SQL), skipping `node_modules`, build output and similar folders.
2. **Classify** each file into a layer with a **Multinomial Naive Bayes** model (`archlens/model.py`). Features are tokens from the folder names, the file name, suffixes such as `.test` or `.controller`, the extension, and the most frequent identifiers in the code. Confidence is calibrated with a temperature fitted on cross-validation hold-out predictions. Every prediction lists the features that drove it.
3. **Resolve imports** into a file dependency graph (`archlens/analyzer.py`).
4. **Analyze the graph**: Tarjan's strongly connected components for cycles; layer-rank checks for violations; fan-in hotspots; Robert C. Martin's afferent/efferent coupling and instability.
5. **Detect the stack** from manifests (package.json, requirements.txt, go.mod, pom.xml …), imports and marker files (Dockerfile, CI workflows, Terraform …) against a built-in table (`archlens/techdb.py`).

### Training data and retraining

- `archlens/corpus.py` generates the seed corpus: 2,240 labeled examples built from naming and code conventions of common stacks. It deliberately mixes in noise and vocabulary from neighbouring layers, so the task is not trivially separable. A copy is written to `archlens/data/seed_corpus.jsonl`.
- If the model places a file in the wrong layer, pick the right layer in the side panel and press **Retrain**. The correction is appended to `archlens/data/user_labels.jsonl` with 5× weight, and the model retrains in about a second.
- To retrain from the command line: `python archlens\train.py`

### Accuracy, honestly

- 5-fold cross-validation on the seed corpus: **98.6%**. Read this as an upper bound, because the corpus is generated from templates.
- Benchmark on `examples/shopfront`, a separate, hand-labeled React + FastAPI project that is not in the training data: **97% (34/35)**.
- Projects that don't follow a layered web or app structure (compilers, CLIs, libraries, dev tools) are classified less reliably. Those files get low confidence and show up under **Insights → Needs review**, where your corrections teach the model.

## Layout

```
archlens/
  server.py      local HTTP server + JSON API (standard library only)
  analyzer.py    scanning, import resolution, components, graph insights
  model.py       Naive Bayes classifier, features, cross-validation
  corpus.py      seed training corpus generator
  train.py       training, calibration, benchmark -> models/layer_model.json
  techdb.py      technology lookup table
  static/        the web interface (vanilla JS, SVG + canvas, no CDN)
examples/shopfront/   demo project + labels.json (benchmark ground truth)
```
