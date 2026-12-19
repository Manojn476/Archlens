"""System design view: what runs, where it keeps data, and what talks to what.

Built from the same scan as the code view, using rules plus the layer classifier's output (no LLM):
  units      deployable programs: manifest roots, Dockerfiles, docker-compose services, Procfile processes
  resources  databases, caches, queues, storage, proxies and external APIs, found from packages,
             connection-string schemes (never the credentials), Docker images and API hosts
  links      unit -> unit over HTTP (client calls matched to server routes), unit -> resource
  checks     a rule-based design review
"""
import os
import posixpath
import re
from collections import Counter, defaultdict, deque
from urllib.parse import urlsplit

import techdb

WEB_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}
COMPOSE_NAMES = {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template", ".env.dist"}
CONFIG_NAMES = ENV_TEMPLATES | {"application.yml", "application.yaml", "application.properties", "appsettings.json",
                                "database.yml", "config.yml", "config.yaml", "settings.yml", "schema.prisma"}
SERVER_FW = {"Express", "Fastify", "Koa", "NestJS", "hapi", "Flask", "Django", "Django REST", "FastAPI", "Starlette",
             "aiohttp", "Tornado", "Gin", "Echo", "Fiber", "Gorilla Mux", "chi", "Spring Boot", "Spring", "Ruby on Rails",
             "Sinatra", "Laravel", "Symfony", "Actix Web", "Axum", "Rocket", "Apollo Server", "Uvicorn", "Gunicorn",
             "Socket.IO", "tRPC"}
SSR_FW = {"Next.js", "Nuxt", "SvelteKit", "Remix", "Astro"}
PY_UI = {"Streamlit", "Gradio", "Dash"}
UI_FW = {"React", "Vue", "Angular", "Svelte", "SolidJS", "Preact", "Next.js", "Nuxt", "SvelteKit", "Remix", "Astro"}
SQL_ENGINES = {"postgres", "mysql", "mariadb", "sqlite", "sqlserver", "oracle", "h2"}
BAAS = {"firebase", "supabase", "firestore"}
DEFAULT_PORTS = {"FastAPI": 8000, "Django": 8000, "Uvicorn": 8000, "Flask": 5000, "Express": 3000, "Next.js": 3000,
                 "NestJS": 3000, "Fastify": 3000, "Koa": 3000, "Spring Boot": 8080, "Gin": 8080, "Echo": 8080,
                 "Fiber": 3000, "Ruby on Rails": 3000, "Vite": 5173, "Laravel": 8000, "Actix Web": 8080, "Axum": 3000}
DATA_PORTS = {5432, 3306, 6379, 27017, 5672, 15672, 9092, 9200, 11211, 1433, 1521, 7687, 4222, 2181}
KIND_TIER = {"client": "client", "mobile": "client", "desktop": "client", "fullstack": "client", "api": "service",
             "worker": "service", "cli": "service", "app": "service", "container": "service", "function": "service"}
RES_TIER = {"database": "data", "cache": "data", "search": "data", "storage": "data", "queue": "messaging",
            "edge": "edge", "external": "external", "auth": "external", "monitoring": "external", "email": "external",
            "ai": "external", "payment": "external"}
LINK_LABEL = {"database": "reads / writes", "cache": "cache", "search": "search", "storage": "files",
              "external": "HTTPS", "auth": "auth", "monitoring": "telemetry", "email": "sends mail", "ai": "API calls",
              "payment": "payments", "edge": "proxies"}
KIND_NAME = {"client": "Web client", "mobile": "Mobile app", "desktop": "Desktop app", "fullstack": "Web app",
             "api": "API service", "worker": "Background worker", "cli": "CLI / script", "app": "Application",
             "container": "Container", "function": "Serverless function", "library": "Shared library"}
GENERIC_DIRS = {"static", "public", "web", "www", "frontend", "client", "ui", "app", "src", "assets", "templates", "js", "scripts"}

# ---- string literals and patterns -------------------------------------------------------
_S = r"""[rRbBuUfF]{0,2}(?P<q>['"`])(?P<s>(?:(?!(?P=q))[^\\\n]|\\.){0,300})(?P=q)"""
_DQ = r'"(?P<s>[^"\n]*)"'

RE_PY_DECOR = re.compile(r"@\s*(?P<recv>[\w\.]+)\.(?P<m>get|post|put|patch|delete|options|head|route|api_route|websocket)\(\s*" + _S + r"(?P<tail>[^\n]*)")
RE_PY_PREFIX = re.compile(r"(?P<var>\w+)\s*=\s*(?:APIRouter|Blueprint)\((?P<args>[^)]*)\)")
RE_PY_INCLUDE = re.compile(r"(?:include_router|register_blueprint)\(\s*(?P<obj>[\w\.]+)(?P<args>[^)]*)\)")
RE_KW_PREFIX = re.compile(r"""(?:url_)?prefix\s*=\s*['"]([^'"]*)['"]""")
RE_METHODS = re.compile(r"""methods\s*=\s*[\[\(]([^\]\)]*)[\]\)]""")
RE_DJANGO = re.compile(r"\b(?:re_)?path\(\s*" + _S + r"(?P<tail>[^\n]*)")
RE_PATH_EQ = re.compile(r"\b(?:path|url|pathname)(?:\s*===?\s*|\.(?:startswith|startsWith)\(\s*)" + _S)
RE_AIOHTTP = re.compile(r"\badd_(?P<m>get|post|put|patch|delete|route)\(\s*" + _S)
RE_STARLETTE = re.compile(r"\b(?:Route|WebSocketRoute)\(\s*" + _S)
RE_JS_ROUTE = re.compile(r"\b(?P<recv>[\w$]+)\.(?P<m>get|post|put|patch|delete|all|options)\(\s*" + _S + r"\s*,")
RE_JS_USE = re.compile(r"\b(?P<recv>[\w$]+)\.use\(\s*" + _S + r"\s*,\s*(?P<id>[\w$\.]+)")
RE_JS_IMPORT_ID = re.compile(r"""(?:import\s+(?P<a>[\w$]+)\s+from\s+|(?:const|let|var)\s+(?P<b>[\w$]+)\s*=\s*require\(\s*)['"](?P<p>[^'"\n]+)['"]""")
RE_NEST_CTRL = re.compile(r"@Controller\(\s*(?:" + _S + r")?")
RE_NEST_M = re.compile(r"@(?P<m>Get|Post|Put|Patch|Delete|All)\(\s*(?:" + _S + r")?\s*\)")
RE_JAVA_MAP = re.compile(r"@(?P<m>Get|Post|Put|Patch|Delete|Request)Mapping\b(?:\(\s*(?:(?:value|path)\s*=\s*)?\{?\s*(?:" + _DQ + r")?(?P<tail>[^)\n]*)\))?")
RE_GO_ROUTE = re.compile(r'\.\s*(?P<m>GET|POST|PUT|PATCH|DELETE|Get|Post|Put|Patch|Delete|HandleFunc|Handle|Any)\(\s*"(?:(?P<m2>GET|POST|PUT|PATCH|DELETE)\s+)?(?P<s>/[^"\n]*)"')
RE_RB_ROUTE = re.compile(r"""^\s*(?P<m>get|post|put|patch|delete)\s+['"](?P<s>[^'"\n]+)['"]""", re.M)
RE_RB_RES = re.compile(r"^\s*resources?\s+:(?P<s>\w+)", re.M)
RE_PHP_ROUTE = re.compile(r"""Route::(?P<m>get|post|put|patch|delete|any)\(\s*['"](?P<s>[^'"\n]*)['"]""")
RE_RS_AXUM = re.compile(r'\.route\(\s*"(?P<s>[^"\n]+)"\s*,\s*(?P<m>get|post|put|patch|delete|any)\b')
RE_RS_ACTIX = re.compile(r'#\[(?P<m>get|post|put|patch|delete)\(\s*"(?P<s>[^"\n]+)"')
RE_CS_ATTR = re.compile(r'\[Http(?P<m>Get|Post|Put|Patch|Delete)(?:\(\s*"(?P<s>[^"\n]*)"\s*\))?\]')
RE_CS_ROUTE = re.compile(r'\[Route\(\s*"(?P<s>[^"\n]*)"\s*\)\]')
RE_CS_MIN = re.compile(r'\bMap(?P<m>Get|Post|Put|Patch|Delete)\(\s*"(?P<s>[^"\n]+)"')
RE_NEXT_EXPORT = re.compile(r"export\s+(?:async\s+)?(?:function|const)\s+(GET|POST|PUT|PATCH|DELETE)\b")

RE_FETCH = re.compile(r"\bfetch\(\s*" + _S + r"(?P<plus>\s*\+)?")
RE_CLIENT = re.compile(r"\b(?P<recv>[\w$]+)\.(?P<m>get|post|put|patch|delete|head|request)\(\s*" + _S + r"(?P<plus>\s*\+)?")
RE_WRAPPER = re.compile(r"(?<![\.\w$])(?P<fn>[\w$]+)\s*\(\s*" + _S + r"(?P<plus>\s*\+)?")
RE_URL_KEY = re.compile(r"\burl\s*:\s*" + _S)
RE_WS = re.compile(r"new\s+WebSocket\(\s*" + _S)
RE_GO_CALL = re.compile(r'\bhttp\.(?P<m>Get|Post|Head)\(\s*"(?P<s>[^"\n]+)"')
RE_JAVA_CALL = re.compile(r'\.(?:getForObject|getForEntity|postForObject|postForEntity|exchange|uri)\(\s*"(?P<s>[^"\n]+)"')
RE_METHOD_KW = re.compile(r"""method\s*[:=]\s*['"`](\w+)['"`]""", re.I)
WRAPPER_FNS = {"api", "apiFetch", "request", "http", "client", "fetcher", "fetchJson", "fetchJSON", "callApi", "apiCall",
               "apiRequest", "useFetch", "useSWR", "$fetch", "ofetch", "ky", "got", "superagent", "axios", "jsonFetch",
               "getJSON", "postJSON", "fetchData", "fetchApi", "apiGet", "apiPost", "httpGet", "httpPost"}
WRAPPER_DENY = {"path", "join", "resolve", "require", "import", "route", "Route", "Link", "navigate", "redirect", "push",
                "replace", "href", "to", "useNavigate", "use", "include", "url", "re_path", "HandleFunc", "startswith",
                "endswith", "test", "it", "describe", "expect", "log", "print", "open", "readFile", "sendFile", "static",
                "mount", "Controller", "add_url_rule", "Get", "Post", "Put", "Delete", "Patch", "matchPath", "createRoute",
                "Redirect", "location", "assign", "rewrite", "proxy", "createProxyMiddleware", "includes", "indexOf",
                "split", "match", "exec", "RegExp", "str", "f", "Path", "URL", "encodeURI", "t", "i18n", "router"}
CLIENT_DENY = {"app", "router", "server", "express", "fastify", "r", "route", "routes", "api_router", "bp", "blueprint",
               "Route", "map", "Map", "params", "searchParams", "headers", "localStorage", "sessionStorage", "cookies",
               "environ", "os", "dict", "kwargs", "request.args", "form", "self", "this", "cache"}
RE_FROM_WORKER = re.compile(r"\b(celery\b.*\bworker|rq\s+worker|sidekiq|dramatiq|bull|consumer|worker|beat|cron|scheduler)\b", re.I)

RE_TASK_DEF = re.compile(r"^\s*@(?:\w+\.)?(?:shared_)?task\b|^\s*@dramatiq\.actor|^\s*@(?:Kafka|Rabbit|Sqs|Jms)Listener\b|new\s+Worker\(|KafkaConsumer\(|\.subscribe\(\s*\{?\s*topics?|consumer\.run\(|basic_consume\(|^\s*include\s+Sidekiq::(?:Worker|Job)|channel\.consume\(", re.M)
RE_TASK_SEND = re.compile(r"\.delay\(|\.apply_async\(|send_task\(|\.enqueue\(|perform_async|basic_publish\(|sendToQueue\(|producer\.send\(|KafkaProducer\(|kafkaTemplate\.send|convertAndSend\(|\bqueue\.add\(")
RE_SCHEDULE = re.compile(r"beat_schedule\s*=|from\s+apscheduler|import\s+apscheduler|BackgroundScheduler\(|['\"]node-cron['\"]|cron\.schedule\(|^\s*@Scheduled\b|\bschedule\.every\(\d", re.M)
RE_CLI = re.compile(r"""if\s+__name__\s*==\s*['"]__main__['"]|\bargparse\b|@click\.command|typer\.Typer\(|program\.command\(|cobra\.Command""")
RE_SSR = re.compile(r"\brender_template\(|TemplateResponse\(|\bres\.render\(|django\.shortcuts\s+import\s+render|\bjinja2\b|\brender\(\s*request\s*,")
RE_AUTH = re.compile(r"Authorization|authenticate|login_required|LoginRequired|@login|jwt|JWT|get_current_user|passport\.|session\[|requireAuth|isAuthenticated|@PreAuthorize|Bearer|OAuth", re.S)
RE_SQLITE = re.compile(r"^\s*(?:import\s+sqlite3|from\s+sqlite3\s+import)", re.M)
RE_SMTP = re.compile(r"^\s*(?:import\s+smtplib|from\s+smtplib\s+import)", re.M)
RE_DJANGO_DB = re.compile(r"django\.db\.backends\.(postgresql|mysql|sqlite3|oracle)")
RE_PRISMA = re.compile(r'provider\s*=\s*"(postgresql|mysql|sqlite|sqlserver|mongodb|cockroachdb)"')
RE_RAILS_DB = re.compile(r"adapter:\s*(postgresql|mysql2|sqlite3|sqlserver)")
RE_AWS_SVC = re.compile(r"""(?:client|resource)\(\s*['"](s3|sqs|dynamodb|cognito-idp)['"]""")
RE_PORTS = [
    re.compile(r"\.listen\(\s*(\d{2,5})\b"), re.compile(r"\bport\s*=\s*(\d{4,5})\b"), re.compile(r"--port[= ](\d{2,5})\b"),
    re.compile(r"\bPORT\b[^\n]{0,30}?(?:\|\||\?\?|\bor\b|,)\s*['\"]?(\d{4,5})"), re.compile(r"server\.port\s*[=:]\s*(\d{2,5})"),
    re.compile(r"ListenAndServe\(\s*\"[^\"]*:(\d{2,5})\""), re.compile(r"\.Run\(\s*\":(\d{2,5})\""), re.compile(r"-p\s+(\d{4,5})\b"),
]
RE_PROXY_TARGET = re.compile(r"https?://(localhost|127\.0\.0\.1|[\w-]+):(\d{2,5})")
RE_NGINX_PROXY = re.compile(r"proxy_pass\s+https?://([\w.-]+)(?::(\d+))?")
RE_NGINX_UP = re.compile(r"upstream\s+([\w.-]+)\s*\{([^}]*)\}", re.S)
RE_NGINX_SRV = re.compile(r"server\s+([\w.-]+)(?::(\d+))?")
RE_DOCKER_FROM = re.compile(r"^\s*FROM\s+(?:--platform=\S+\s+)?(\S+)", re.M | re.I)
RE_DOCKER_EXPOSE = re.compile(r"^\s*EXPOSE\s+([\d\s/tcpud]+)", re.M | re.I)
RE_HEALTH = re.compile(r"/(health|healthz|healthcheck|ready|readyz|live|livez|ping|status)\b", re.I)
RE_SECRETS = [
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Stripe live secret key", re.compile(r"\bsk_live_[0-9a-zA-Z]{20,}")),
    ("OpenAI-style API key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("Password in a connection string", re.compile(r"://[^:/\s'\"@{}$<]+:(?P<v>[^@\s'\"/{}$<%]{4,})@")),
    ("Hard-coded secret", re.compile(r"""(?i)\b(?:password|passwd|secret|secret_key|api_key|apikey|access_token|auth_token|client_secret|private_key)\b\s*[:=]\s*['"](?P<v>[^'"\s]{8,})['"]""")),
]
PLACEHOLDER = re.compile(r"(?i)example|change|your|xxx|placeholder|dummy|sample|test|secret|password|<|\$\{|\{\{|\*\*\*|todo|replace|fake|insecure|dev|local")


RE_TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|__mocks__|spec|specs|e2e|cypress|testing|fixtures)/|(^|/)test_[^/]*$|_test\.\w+$|\.(test|spec)\.\w+$|(^|/)conftest\.py$|(^|/)setupTests\.")


def is_test(f):
    return bool(RE_TEST_PATH.search(f))


def _line(text, pos):
    return text.count("\n", 0, pos) + 1


def norm_path(p):
    """Comparable route / call path: parameters become {}."""
    p = p.split("?")[0].split("#")[0].strip()
    p = re.sub(r"\$\{[^}]*\}", "{}", p)
    p = re.sub(r"\{[^}]*\}", "{}", p)
    p = re.sub(r"<[^>]*>", "{}", p)
    p = re.sub(r"(?<=/):\w+\??", "{}", p)
    p = re.sub(r"\[\.{0,3}[^\]]*\]", "{}", p)
    p = re.sub(r"\(\?P<\w+>[^)]*\)", "{}", p)
    p = p.lstrip("^").rstrip("$")
    if not p.startswith("/"):
        p = "/" + p
    p = re.sub(r"/+", "/", p)
    return p.rstrip("/") or "/"


def _segs(p):
    return [s for s in p.split("/") if s]


def match_score(call, route):
    """3 = same path, 2 = same after a short prefix like /api, 0 = no match."""
    a, b = _segs(call), _segs(route)
    if not a or not b:
        return 3 if a == b else 0
    eq = lambda x, y: x == y or x == "{}" or y == "{}"
    lit = lambda xs, ys: any(x == y and x != "{}" for x, y in zip(xs, ys))
    if len(a) == len(b) and all(eq(x, y) for x, y in zip(a, b)) and lit(a, b):
        return 3
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    extra = len(long_) - len(short)
    if 0 < extra <= 2:
        tail = long_[extra:]
        if all(eq(x, y) for x, y in zip(short, tail)) and lit(short, tail):
            return 2
    return 0


# ---- a small YAML subset (enough for docker-compose and Kubernetes manifests) ---------------
_KEY = re.compile(r"""^(?P<k>"[^"]*"|'[^']*'|[^\s'"\[\]{}#&*!|>%@`-][^:]*?|-[^\s:][^:]*?)\s*:(?:\s+(?P<v>.*)|$)""")


def _strip_comment(s):
    q = None
    for i, ch in enumerate(s):
        if q:
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
        elif ch == "#" and (i == 0 or s[i - 1] in " \t"):
            return s[:i].rstrip()
    return s


def _scalar(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        return s[1:-1]
    if s.startswith("[") and s.endswith("]"):
        return [_scalar(x) for x in s[1:-1].split(",") if x.strip()]
    if s.startswith("{") and s.endswith("}"):
        out = {}
        for part in s[1:-1].split(","):
            if ":" in part:
                k, v = part.split(":", 1)
                out[_scalar(k)] = _scalar(v)
        return out
    return s


def mini_yaml(text):
    lines, block = [], None
    for raw in text.replace("\t", "  ").splitlines():
        if not raw.strip():
            continue
        ind = len(raw) - len(raw.lstrip(" "))
        if block is not None:
            if ind > block:
                lines[-1][2].append(raw.strip())
                continue
            block = None
        s = _strip_comment(raw.strip())
        if not s or s in ("---", "..."):
            continue
        lines.append([ind, s, None])
        m = _KEY.match(s)
        if m and (m.group("v") or "").strip() in ("|", ">", "|-", ">-", "|+", ">+"):
            block, lines[-1][2] = ind, []
    try:
        val, _ = _parse(lines, 0)
        return val
    except (IndexError, ValueError, RecursionError):
        return None


def _parse(lines, i):
    if i >= len(lines):
        return None, i
    if lines[i][1] == "-" or lines[i][1].startswith("- "):
        return _parse_list(lines, i, lines[i][0])
    return _parse_map(lines, i, lines[i][0])


def _parse_list(lines, i, ind):
    out = []
    while i < len(lines) and lines[i][0] >= ind:
        if lines[i][0] > ind or not (lines[i][1] == "-" or lines[i][1].startswith("- ")):
            if lines[i][0] == ind:
                break
            i += 1
            continue
        content = lines[i][1]
        rest = content[1:].lstrip()
        if not rest:
            i += 1
            if i < len(lines) and lines[i][0] > ind:
                v, i = _parse(lines, i)
                out.append(v)
            else:
                out.append(None)
            continue
        if _KEY.match(rest):
            lines[i] = [ind + len(content) - len(rest), rest, lines[i][2]]
            v, i = _parse_map(lines, i, lines[i][0])
            out.append(v)
        else:
            out.append(_scalar(rest))
            i += 1
    return out, i


def _parse_map(lines, i, ind):
    out = {}
    while i < len(lines) and lines[i][0] >= ind:
        if lines[i][0] > ind:
            i += 1
            continue
        s = lines[i][1]
        if s.startswith("- "):
            break
        m = _KEY.match(s)
        if not m:
            i += 1
            continue
        key, rest, block = _scalar(m.group("k")), (m.group("v") or "").strip(), lines[i][2]
        i += 1
        if block is not None:
            out[key] = " ".join(block)
        elif rest:
            out[key] = _scalar(rest)
        elif i < len(lines) and (lines[i][0] > ind or (lines[i][0] == ind and lines[i][1].startswith("-"))):
            out[key], i = _parse(lines, i)
        else:
            out[key] = None
    return out, i


def _as_list(v):
    if v is None:
        return []
    if isinstance(v, dict):
        return list(v.keys())
    if isinstance(v, list):
        return v
    return [v]


def _as_text(v):
    if v is None:
        return ""
    if isinstance(v, dict):
        return " ".join(f"{k}={x}" for k, x in v.items())
    if isinstance(v, list):
        return " ".join(str(x) for x in v)
    return str(v)


def _image_key(image):
    base = str(image).split("@")[0].rsplit("/", 1)[-1].split(":")[0].lower()
    return base, techdb.IMAGES.get(base)


# ---- the builder ------------------------------------------------------------------------
class _Builder:
    def __init__(self, root, files, others, contents, nodes, edges, reader, project_name):
        self.root, self.reader, self.project = root, reader, project_name
        self.nodes = nodes
        self.code = {f: contents.get(f, "") for f in files}
        self.adj = defaultdict(list)
        for e in edges:
            self.adj[e["s"]].append(e["t"])
        self.others = others
        self.conf = {}
        for rel in others:
            base = posixpath.basename(rel)
            low = rel.lower()
            if (base in CONFIG_NAMES or base in COMPOSE_NAMES or base in techdb.MANIFESTS or base == "Dockerfile"
                    or base.endswith(".dockerfile") or base in ("nginx.conf", "Procfile", "serverless.yml", "Caddyfile")
                    or (base.endswith(".conf") and "nginx" in low)
                    or (low.endswith((".yml", ".yaml")) and ("k8s/" in low or "kubernetes/" in low or "helm/" in low))):
                if len(self.conf) < 400:
                    self.conf[rel] = reader(rel)[:200_000]
        for f in files:  # front-end tool configs live in code files
            if re.match(r"(vite|next|nuxt|vue|svelte|webpack)\.config\.|setupProxy\.|proxy\.conf\.", posixpath.basename(f)):
                self.conf.setdefault(f, contents.get(f, ""))
        self.res = {}  # key -> resource node
        self.links = {}  # (s, t, kind) -> link
        self.secrets = []

    # -- helpers --
    def add_res(self, key, text, file=None):
        info = techdb.RESOURCES.get(key) or {"name": key, "kind": "external"}
        r = self.res.setdefault(key, {"id": "r:" + key, "key": key, "kind": info["kind"], "name": info["name"],
                                      "evidence": [], "sub": ""})
        ev = {"text": text, "file": file}
        if ev not in r["evidence"] and len(r["evidence"]) < 14:
            r["evidence"].append(ev)
        return r

    def link(self, s, t, kind, label, evidence=None, async_=False, unresolved=False, endpoint=None, n=1):
        k = (s, t, kind)
        L = self.links.get(k)
        if not L:
            L = self.links[k] = {"id": f"l{len(self.links)}", "s": s, "t": t, "kind": kind, "label": label, "n": 0,
                                 "async": async_, "unresolved": unresolved, "evidence": [], "endpoints": []}
        L["n"] += n
        L["unresolved"] = L["unresolved"] and unresolved
        if evidence and evidence not in L["evidence"] and len(L["evidence"]) < 12:
            L["evidence"].append(evidence)
        if endpoint and endpoint not in L["endpoints"] and len(L["endpoints"]) < 60:
            L["endpoints"].append(endpoint)
        return L

    # -- codebases --
    def codebases(self):
        roots = set()
        for rel in list(self.others) + list(self.code):
            base = posixpath.basename(rel)
            if base in techdb.MANIFESTS or base == "Dockerfile":
                roots.add(posixpath.dirname(rel))
        def owner(f, rs):
            best = None
            for r in rs:
                if r == "" or f.startswith(r + "/"):
                    if best is None or len(r) > len(best):
                        best = r
            return best
        orphans = [f for f in self.code if owner(f, roots) is None]
        tops = Counter(f.split("/")[0] if "/" in f else "" for f in orphans)
        for top, n in tops.items():
            if n >= 3 or top == "":
                roots.add(top)
        if not roots:
            roots.add("")
        cbs = {r: {"dir": r, "files": [], "tests": []} for r in roots}
        for f in self.code:
            r = owner(f, roots)
            if r is None:
                continue
            (cbs[r]["tests"] if is_test(f) else cbs[r]["files"]).append(f)
        for r, cb in list(cbs.items()):
            if not cb["files"] or (len(cb["files"]) <= 3 and all(self.nodes[f]["layer"] in ("config", "test", "util") for f in cb["files"])
                                   and len(cbs) > 1 and not self._has_docker(r)):
                del cbs[r]  # tiny tooling roots (eslint / vite configs at a workspace root)
        self.cbs = cbs
        for cb in cbs.values():
            self.inspect(cb)
        self.split_mixed()

    def _has_docker(self, r):
        return any(posixpath.dirname(p) == r and posixpath.basename(p) == "Dockerfile" for p in self.conf)

    def inspect(self, cb):
        r = cb["dir"]
        under = lambda p: r == "" or p.startswith(r + "/")
        pk = set()
        for rel, text in self.conf.items():
            base = posixpath.basename(rel)
            if base in techdb.MANIFESTS and posixpath.dirname(rel) == r:
                pk |= set(self._manifest_names(base, text))
        ext_names = set()
        for f in cb["files"]:
            ext_names |= set(self.nodes[f]["externals"])
        pk |= ext_names
        cb["packages"] = pk
        fw = {}
        for n in pk:
            hit = techdb.PACKAGES.get(n.lower()) or (techdb.lookup(n) if n in ext_names else None)
            if hit:
                fw[hit[0]] = hit[1]
        cb["fw"] = fw
        cb["layers"] = Counter(self.nodes[f]["layer"] for f in cb["files"])
        cb["langs"] = Counter()
        for f in cb["files"]:
            cb["langs"][self.nodes[f]["lang"]] += self.nodes[f]["loc"]
        cb["routes"], cb["calls"] = [], []
        cb["consumers"], cb["producers"] = [], []
        cb["schedule"] = cb["cli"] = cb["ssr"] = cb["auth"] = False
        cb["file_res"] = {}
        for f in cb["files"]:
            text = self.code[f]
            spans = self.routes_in(cb, f, text)
            self.calls_in(cb, f, text, spans)
            if RE_TASK_DEF.search(text):
                cb["consumers"].append(f)
            if RE_TASK_SEND.search(text):
                cb["producers"].append(f)
            cb["schedule"] |= bool(RE_SCHEDULE.search(text))
            cb["cli"] |= bool(RE_CLI.search(text))
            cb["ssr"] |= bool(RE_SSR.search(text))
            cb["auth"] |= bool(RE_AUTH.search(text))
            cb["file_res"][f] = self.file_resources(f, text)
            self.scan_secrets(f, text)
        self.prefix_routes(cb)
        # graphql / trpc single endpoints
        if pk & {"apollo-server", "@apollo/server", "graphql-yoga", "strawberry", "graphene", "ariadne", "mercurius", "express-graphql"}:
            cb["routes"].append({"method": "POST", "path": "/graphql", "raw": "/graphql", "file": cb["files"][0], "line": 1, "fw": "GraphQL"})
        if pk & {"@apollo/client", "urql", "graphql-request", "apollo-boost"}:
            cb["calls"].append({"method": "POST", "path": "/graphql", "raw": "/graphql", "file": cb["files"][0], "line": 1, "host": None, "port": None})
        conf_res = {}
        for rel, text in self.conf.items():
            if not under(rel) or self._owner_cb(rel) != r or posixpath.basename(rel) in COMPOSE_NAMES:
                continue
            base = posixpath.basename(rel)
            if base in techdb.MANIFESTS:
                if posixpath.dirname(rel) != r:
                    continue
                for n in self._manifest_names(base, text):
                    key = techdb.PKG_RESOURCE.get(n) or (techdb.resource_for(n) if base == "go.mod" and "/" in n else None)
                    if key:
                        conf_res.setdefault(key, f"{n} in {rel}")
            for key, how in self.text_resources(text):
                conf_res.setdefault(key, f"{how} in {rel}")
            self.scan_secrets(rel, text, config=True)
        cb["conf_res"] = conf_res
        cb["ports"] = self.ports_for(cb)
        cb["proxy"] = []
        for rel, text in self.conf.items():
            base = posixpath.basename(rel)
            if under(rel) and self._owner_cb(rel) == r and (re.match(r"(vite|next|nuxt|vue|webpack)\.config\.|setupProxy\.|proxy\.conf\.", base) or (base == "package.json" and posixpath.dirname(rel) == r)):
                for m in RE_PROXY_TARGET.finditer(text):
                    cb["proxy"].append({"host": m.group(1), "port": int(m.group(2)), "file": rel})

    def _owner_cb(self, rel):
        best = None
        for r in getattr(self, "cbs", {"": None}):
            if r == "" or rel.startswith(r + "/"):
                if best is None or len(r) > len(best):
                    best = r
        return best

    def _manifest_names(self, base, text):
        if base in ("package.json", "composer.json"):
            import json
            try:
                doc = json.loads(text)
            except ValueError:
                return []
            names = []
            for key in ("dependencies", "devDependencies", "peerDependencies", "require"):
                names += list((doc.get(key) or {}).keys())
            return names
        return [t.lower() for t in techdb._TOKEN.findall(text)]

    def text_resources(self, text):
        out = []
        for m in techdb.RE_SCHEME.finditer(text):
            key = techdb.SCHEMES.get(m.group(1).lower())
            if key:
                out.append((key, m.group(1).lower() + "://"))
        for m in techdb.RE_JDBC.finditer(text):
            key = techdb.SCHEMES.get({"postgresql": "postgres"}.get(m.group(1).lower(), m.group(1).lower()))
            if key:
                out.append((key, "jdbc:" + m.group(1).lower()))
        for m in RE_PRISMA.finditer(text):
            key = {"postgresql": "postgres", "cockroachdb": "postgres"}.get(m.group(1), m.group(1))
            out.append((key, f'Prisma provider "{m.group(1)}"'))
        for m in RE_RAILS_DB.finditer(text):
            out.append(({"postgresql": "postgres", "mysql2": "mysql", "sqlite3": "sqlite", "sqlserver": "sqlserver"}[m.group(1)], "adapter " + m.group(1)))
        return out

    def file_resources(self, f, text):
        out = {}
        for ext in self.nodes[f]["externals"]:
            key = techdb.resource_for(ext)
            if key:
                out.setdefault(key, f"imports {ext}")
        for key, how in self.text_resources(text):
            out.setdefault(key, how)
        if RE_SQLITE.search(text):
            out.setdefault("sqlite", "imports sqlite3")
        if RE_SMTP.search(text):
            out.setdefault("smtp", "imports smtplib")
        for m in RE_DJANGO_DB.finditer(text):
            out.setdefault({"postgresql": "postgres", "sqlite3": "sqlite"}.get(m.group(1), m.group(1)), "Django database ENGINE")
        if "aws" in out:
            for m in RE_AWS_SVC.finditer(text):
                out.setdefault({"cognito-idp": "cognito"}.get(m.group(1), m.group(1)), f"boto3 {m.group(1)} client")
        return out

    def scan_secrets(self, f, text, config=False):
        if len(self.secrets) >= 25 or posixpath.basename(f) in ENV_TEMPLATES:
            return
        for title, rx in RE_SECRETS:
            for m in rx.finditer(text):
                v = m.groupdict().get("v")
                if v is not None and PLACEHOLDER.search(v):
                    continue
                line = _line(text, m.start())
                if any(x["file"] == f and x["line"] == line for x in self.secrets):
                    continue
                self.secrets.append({"text": title, "file": f, "line": line})
                if len(self.secrets) >= 25:
                    return
                break

    # -- routes --
    def routes_in(self, cb, f, text):
        ext = posixpath.splitext(f)[1].lower()
        out, spans = cb["routes"], []
        add = lambda m, path, pos, fw: out.append({"method": m.upper(), "path": norm_path(path), "raw": path, "file": f, "line": _line(text, pos), "fw": fw})
        server_js = ext in WEB_EXT and (bool(set(cb.get("fw", {})) & SERVER_FW) or bool(re.search(
            r"""from\s+['"](?:express|fastify|koa|@koa/router|koa-router|hono|restify)['"]|require\(\s*['"](?:express|fastify|koa|koa-router|hono|restify)['"]""", text)))
        if ext == ".py":
            for m in RE_PY_DECOR.finditer(text):
                meth, before = m.group("m"), len(out)
                if meth in ("route", "api_route"):
                    ms = RE_METHODS.search(m.group("tail") or "")
                    for x in (re.findall(r"\w+", ms.group(1)) if ms else ["GET"]):
                        add(x, m.group("s"), m.start(), "Python")
                else:
                    add("WS" if meth == "websocket" else meth, m.group("s"), m.start(), "Python")
                for rt in out[before:]:
                    rt["recv"] = m.group("recv").split(".")[-1]
                spans.append((m.start(), m.end()))
            if posixpath.basename(f) == "urls.py":
                for m in RE_DJANGO.finditer(text):
                    if "include(" not in (m.group("tail") or ""):
                        add("*", m.group("s"), m.start(), "Django")
            for rx in (RE_AIOHTTP,):
                for m in rx.finditer(text):
                    add(m.group("m") if m.group("m") != "route" else "*", m.group("s"), m.start(), "aiohttp")
            for m in RE_STARLETTE.finditer(text):
                if m.group("s").startswith("/"):
                    add("*", m.group("s"), m.start(), "Starlette")
        if (ext == ".py" or server_js) and self.nodes[f]["layer"] != "ui":  # hand-written servers: if path == "/x"
            for m in RE_PATH_EQ.finditer(text):
                if m.group("s").startswith("/") and len(m.group("s")) > 1:
                    add("*", m.group("s"), m.start(), "HTTP server")
                    spans.append((m.start(), m.end()))
        if ext in WEB_EXT:
            if server_js and self.nodes[f]["layer"] != "ui":
                for m in RE_JS_ROUTE.finditer(text):
                    recv = m.group("recv")
                    if m.group("s").startswith("/") and (recv in ("app", "router", "server", "api", "fastify", "r", "routes", "route", "hono", "v1") or recv.lower().endswith("router")):
                        add(m.group("m") if m.group("m") != "all" else "*", m.group("s"), m.start(), "Node")
                        out[-1]["recv"] = recv
                        spans.append((m.start(), m.end()))
            if "@Controller" in text:
                cm = RE_NEST_CTRL.search(text)
                base = (cm.group("s") or "") if cm else ""
                for m in RE_NEST_M.finditer(text):
                    add(m.group("m") if m.group("m") != "All" else "*", "/" + base.strip("/") + "/" + (m.group("s") or "").strip("/"), m.start(), "NestJS")
            self.file_routes(f, text, add)
        if ext in (".java", ".kt"):
            cls = re.search(r"\bclass\s+\w+", text)
            cpos = cls.start() if cls else 0
            prefix = ""
            for m in RE_JAVA_MAP.finditer(text):
                if m.start() < cpos and m.group("m") == "Request":
                    prefix = m.group("s") or ""
                    continue
                meth = m.group("m")
                if meth == "Request":
                    mm = re.search(r"RequestMethod\.(\w+)", m.group("tail") or "")
                    meth = mm.group(1) if mm else "*"
                add(meth, "/" + prefix.strip("/") + "/" + (m.group("s") or "").strip("/"), m.start(), "Spring")
        if ext == ".go":
            for m in RE_GO_ROUTE.finditer(text):
                meth = m.group("m2") or m.group("m")
                add("*" if meth in ("HandleFunc", "Handle", "Any") else meth, m.group("s"), m.start(), "Go")
        if ext == ".rb" and (posixpath.basename(f) == "routes.rb" or "sinatra" in text.lower()):
            for m in RE_RB_ROUTE.finditer(text):
                add(m.group("m"), m.group("s"), m.start(), "Ruby")
            for m in RE_RB_RES.finditer(text):
                add("*", "/" + m.group("s"), m.start(), "Rails")
                add("*", "/" + m.group("s") + "/{}", m.start(), "Rails")
        if ext == ".php":
            api_prefix = "/api" if f.endswith("routes/api.php") else ""
            for m in RE_PHP_ROUTE.finditer(text):
                add(m.group("m") if m.group("m") != "any" else "*", api_prefix + "/" + m.group("s").strip("/"), m.start(), "Laravel")
        if ext == ".rs":
            for rx in (RE_RS_AXUM, RE_RS_ACTIX):
                for m in rx.finditer(text):
                    add(m.group("m") if m.group("m") != "any" else "*", m.group("s"), m.start(), "Rust")
        if ext == ".cs":
            cr = RE_CS_ROUTE.search(text)
            base = (cr.group("s") if cr else "").replace("[controller]", re.sub(r"Controller\.cs$", "", posixpath.basename(f)).lower())
            for m in RE_CS_ATTR.finditer(text):
                add(m.group("m"), "/" + base.strip("/") + "/" + (m.group("s") or "").strip("/"), m.start(), "ASP.NET")
            for m in RE_CS_MIN.finditer(text):
                add(m.group("m"), m.group("s"), m.start(), "ASP.NET")
        return spans

    def file_routes(self, f, text, add):
        """File-system routes: Next.js (pages/api, app/**/route), SvelteKit (+server), Nuxt (server/api)."""
        p = re.sub(r"^(?:.*/)?src/", "", f)
        m = re.match(r"(?:.*/)?pages/(api/.+)\.(?:js|jsx|ts|tsx)$", p)
        if m:
            add("*", "/" + re.sub(r"/index$", "", m.group(1)), 0, "Next.js")
            return
        m = re.match(r"(?:.*/)?app/(.*?)/?route\.(?:js|ts)$", p)
        if m:
            path = "/" + "/".join(s for s in m.group(1).split("/") if not (s.startswith("(") and s.endswith(")")))
            ms = RE_NEXT_EXPORT.findall(text) or ["*"]
            for x in ms:
                add(x, path, 0, "Next.js")
            return
        m = re.match(r"(?:.*/)?routes/(.*?)/?\+server\.(?:js|ts)$", p)
        if m:
            for x in RE_NEXT_EXPORT.findall(text) or ["*"]:
                add(x, "/" + m.group(1), 0, "SvelteKit")
            return
        m = re.match(r"(?:.*/)?server/(api/.+?)(?:\.(get|post|put|patch|delete))?\.(?:js|ts)$", f)
        if m:
            add(m.group(2) or "*", "/" + re.sub(r"/index$", "", m.group(1)), 0, "Nuxt")

    def prefix_routes(self, cb):
        """Router prefixes: APIRouter(prefix=), include_router(..., prefix=), Blueprint(url_prefix=), app.use('/x', router)."""
        by_var, inc = {}, {}
        js_mount = defaultdict(list)  # file -> prefixes
        for f in cb["files"]:
            text, ext = self.code[f], posixpath.splitext(f)[1].lower()
            if ext == ".py":
                for m in RE_PY_PREFIX.finditer(text):
                    pm = RE_KW_PREFIX.search(m.group("args"))
                    if pm:
                        by_var[(f, m.group("var"))] = pm.group(1)
                for m in RE_PY_INCLUDE.finditer(text):
                    pm = RE_KW_PREFIX.search(m.group("args"))
                    if pm:
                        alias = [p for p in m.group("obj").split(".") if p not in ("router", "bp", "blueprint", "api")]
                        inc[alias[-1] if alias else m.group("obj").split(".")[-1]] = pm.group(1)
            elif ext in WEB_EXT:
                ids = {}
                for m in RE_JS_IMPORT_ID.finditer(text):
                    ids[m.group("a") or m.group("b")] = m.group("p")
                for m in RE_JS_USE.finditer(text):
                    ident = m.group("id").split(".")[0]
                    target = ids.get(ident)
                    if target and target.startswith("."):
                        base = posixpath.normpath(posixpath.join(posixpath.dirname(f), target))
                        for cand in (base, *(base + e for e in (".js", ".ts", ".mjs", "/index.js", "/index.ts"))):
                            if cand in self.code:
                                js_mount[cand].append(m.group("s"))
                                break
        for rt in cb["routes"]:
            f, stem = rt["file"], posixpath.splitext(posixpath.basename(rt["file"]))[0]
            pre = by_var.get((f, rt.get("recv", "")), "")
            outer = inc.get(stem) or inc.get(rt.get("recv", ""), "")
            mounts = js_mount.get(f, [])
            full = "/".join(x.strip("/") for x in (outer, pre, (mounts[0] if mounts else ""), rt["raw"]) if x and x.strip("/"))
            rt["path"] = norm_path("/" + full)
        seen, uniq = set(), []
        for rt in cb["routes"]:
            k = (rt["method"], rt["path"], rt["file"])
            if k not in seen:
                seen.add(k)
                uniq.append(rt)
        cb["routes"] = uniq[:400]

    # -- calls --
    def calls_in(self, cb, f, text, spans):
        inside = lambda pos: any(a <= pos < b for a, b in spans)
        found = []

        def add(raw, pos, method=None, plus=False, end=None):
            raw = raw.strip()
            if not raw or inside(pos):
                return
            host = port = None
            if raw.startswith(("http://", "https://", "ws://", "wss://")):
                try:
                    u = urlsplit(raw.replace("${", "{"))
                except ValueError:
                    return
                h = (u.hostname or "")
                if "{" in (u.netloc or "") or not h:
                    path = u.path or "/"
                else:
                    host, path = h.lower(), u.path or "/"
                    try:
                        port = u.port
                    except ValueError:
                        port = None
            elif raw.startswith(("${", "{")):
                close = raw.find("}")
                path = raw[close + 1:] if close >= 0 else ""
                if not path.startswith("/"):
                    return
            elif raw.startswith("/"):
                path = raw
                if raw.startswith("//"):
                    return
            else:
                return
            if plus:
                path = path.rstrip("/") + "/{}"
            if method is None:
                win = text[end or pos: (end or pos) + 260]
                mm = RE_METHOD_KW.search(win.split(")")[0] if ")" in win[:200] else win)
                method = mm.group(1).upper() if mm else "GET"
            p = norm_path(path)
            if host is None and (p == "/" or re.match(r"^/(static|assets|images|img|fonts|css|js|favicon)", p) or re.search(r"\.(png|jpe?g|svg|css|js|ico|gif|webp|woff2?|html|json|txt|md)$", p)):
                return
            found.append({"method": method.upper(), "path": p, "raw": raw[:120], "file": f, "line": _line(text, pos), "host": host, "port": port})

        for m in RE_FETCH.finditer(text):
            add(m.group("s"), m.start(), None, bool(m.group("plus")), m.end())
        for m in RE_CLIENT.finditer(text):
            if m.group("recv") in CLIENT_DENY:
                continue
            meth = m.group("m")
            add(m.group("s"), m.start(), None if meth == "request" else meth, bool(m.group("plus")), m.end())
        for m in RE_WRAPPER.finditer(text):
            fn, s = m.group("fn"), m.group("s")
            if fn in WRAPPER_DENY or fn == "fetch":
                continue
            if (fn in WRAPPER_FNS and s.startswith(("/", "http", "${"))) or re.match(r"^/(api|v\d+|graphql|rest)(/|$)", s):
                win = text[m.end(): m.end() + 200]
                mm = RE_METHOD_KW.search(win) or re.match(r"""\s*,[^,)]*,\s*['"`](GET|POST|PUT|PATCH|DELETE)['"`]""", win, re.I)
                add(s, m.start(), mm.group(1) if mm else "*", bool(m.group("plus")), m.end())
        for m in RE_URL_KEY.finditer(text):
            if m.group("s").startswith(("/api", "http")):
                add(m.group("s"), m.start(), None, False, m.end())
        for m in RE_WS.finditer(text):
            add(m.group("s"), m.start(), "WS")
        for m in RE_GO_CALL.finditer(text):
            add(m.group("s"), m.start(), m.group("m"))
        for m in RE_JAVA_CALL.finditer(text):
            add(m.group("s"), m.start(), "*")
        seen = set()
        for c in found:
            k = (c["method"], c["path"], c["host"], c["line"])
            if k not in seen:
                seen.add(k)
                cb["calls"].append(c)
        del cb["calls"][600:]

    def ports_for(self, cb):
        ports = set()
        r = cb["dir"]
        texts = [self.code[f] for f in cb["files"] if self.nodes[f]["layer"] in ("config", "api", "service")][:200]
        for rel, text in self.conf.items():
            if (r == "" or rel.startswith(r + "/")) and self._owner_cb(rel) == r:
                texts.append(text)
                if posixpath.basename(rel) == "Dockerfile":
                    for m in RE_DOCKER_EXPOSE.finditer(text):
                        ports |= {int(x) for x in re.findall(r"\d{2,5}", m.group(1))}
        for t in texts:
            for rx in RE_PORTS:
                for m in rx.finditer(t):
                    ports.add(int(m.group(1)))
        ports -= DATA_PORTS
        if not ports:
            for fw in cb["fw"]:
                if fw in DEFAULT_PORTS and (fw in SERVER_FW or fw == "Vite" or fw in SSR_FW):
                    ports.add(DEFAULT_PORTS[fw])
        return ports

    def split_mixed(self):
        """A codebase with server routes plus a folder of browser code (e.g. static/) is two runtime pieces."""
        for r, cb in list(self.cbs.items()):
            web = [f for f in cb["files"] if posixpath.splitext(f)[1].lower() in WEB_EXT]
            rest = [f for f in cb["files"] if f not in set(web)]
            if len(web) < 2 or len(rest) < 2 or not cb["routes"]:
                continue
            if any(rt["file"] in set(web) for rt in cb["routes"]):
                continue
            common = posixpath.commonpath(web) if len(web) > 1 else posixpath.dirname(web[0])
            if common == r:
                continue
            ui = sum(1 for f in web if self.nodes[f]["layer"] in ("ui", "util"))
            calls = any(c["file"] in set(web) for c in cb["calls"])
            webdir = any(part.lower() in GENERIC_DIRS | {"js", "scripts"} for part in common.split("/"))
            if not (ui / len(web) >= 0.5 or calls or webdir):
                continue
            sub = {"dir": common, "files": web, "tests": [], "split_from": r}
            cb["files"] = rest
            self.inspect_split(cb, sub)
            self.cbs[common] = sub

    def inspect_split(self, cb, sub):
        for key in ("routes", "calls", "consumers", "producers"):
            mine = [x for x in cb[key] if (x["file"] if isinstance(x, dict) else x) in set(sub["files"])]
            sub[key] = mine
            cb[key] = [x for x in cb[key] if x not in mine]
        sub["packages"] = set()
        for f in sub["files"]:
            sub["packages"] |= set(self.nodes[f]["externals"])
        sub["fw"] = {}
        for n in sub["packages"]:
            hit = techdb.lookup(n)
            if hit:
                sub["fw"][hit[0]] = hit[1]
        sub["layers"] = Counter(self.nodes[f]["layer"] for f in sub["files"])
        sub["langs"] = Counter()
        for f in sub["files"]:
            sub["langs"][self.nodes[f]["lang"]] += self.nodes[f]["loc"]
        for c in (cb, sub):
            c["layers"] = Counter(self.nodes[f]["layer"] for f in c["files"])
            c["langs"] = Counter()
            for f in c["files"]:
                c["langs"][self.nodes[f]["lang"]] += self.nodes[f]["loc"]
        sub["file_res"] = {f: cb["file_res"].pop(f) for f in sub["files"] if f in cb["file_res"]}
        sub["conf_res"], sub["ports"], sub["proxy"] = {}, set(), []
        sub["schedule"] = sub["cli"] = sub["ssr"] = False
        sub["auth"] = any(RE_AUTH.search(self.code[f]) for f in sub["files"])

    # -- classification --
    def kind_of(self, cb):
        cats = set(cb["fw"].values())
        names = set(cb["fw"])
        n = max(1, sum(cb["layers"].values()))
        ui = cb["layers"]["ui"] / n
        web = sum(1 for f in cb["files"] if posixpath.splitext(f)[1].lower() in WEB_EXT) / max(1, len(cb["files"]))
        if "Mobile" in cats or any(self.nodes[f]["lang"] == "Dart" for f in cb["files"][:50]):
            return "mobile"
        if "Desktop" in cats:
            return "desktop"
        if names & PY_UI:
            return "fullstack"
        if names & UI_FW or (cb.get("split_from") is not None):
            return "fullstack" if (names & SSR_FW and cb["routes"]) else "client"
        if cb["routes"] or names & SERVER_FW:
            return "fullstack" if (cb["ssr"] and ui >= 0.25) else "api"
        if "serverless.yml" in {posixpath.basename(p) for p in self.conf if self._owner_cb(p) == cb["dir"]}:
            return "function"
        if cb["consumers"]:
            return "worker"
        if ui >= 0.5 and web >= 0.5:
            return "client"
        if cb["cli"] or "CLI" in cats:
            return "cli"
        if cb.get("imported"):
            return "library"
        return "app"

    def headline(self, cb, kind):
        order = (PY_UI | UI_FW | SERVER_FW) if kind != "mobile" else set()
        pick = [n for n in cb["fw"] if n in order and n not in ("Uvicorn", "Gunicorn", "Socket.IO")]
        pri = ["Next.js", "Nuxt", "SvelteKit", "Remix", "Astro", "React", "Vue", "Angular", "Svelte", "SolidJS", "Preact",
               "Streamlit", "Gradio", "Dash", "FastAPI", "Django", "Flask", "NestJS", "Express", "Fastify", "Koa", "Spring Boot",
               "Gin", "Echo", "Fiber", "Ruby on Rails", "Laravel", "Actix Web", "Axum"]
        pick.sort(key=lambda x: pri.index(x) if x in pri else 99)
        if kind == "mobile":
            pick = [n for n, c in cb["fw"].items() if c == "Mobile"] or (["Flutter"] if any(self.nodes[f]["lang"] == "Dart" for f in cb["files"]) else [])
        lang = cb["langs"].most_common(1)[0][0] if cb["langs"] else ""
        if kind == "worker":
            q = [n for n, c in cb["fw"].items() if c == "Messaging"]
            pick = q + pick
        return " · ".join(x for x in (pick[0] if pick else "", lang) if x)

    # -- compose, Dockerfiles, Procfile, nginx --
    def runtime(self):
        compose = {}
        for rel, text in self.conf.items():
            if posixpath.basename(rel) not in COMPOSE_NAMES:
                continue
            doc = mini_yaml(text) or {}
            svcs = doc.get("services") if isinstance(doc, dict) else None
            if not isinstance(svcs, dict):
                svcs = {k: v for k, v in (doc.items() if isinstance(doc, dict) else []) if isinstance(v, dict) and ("image" in v or "build" in v)}
            base_dir = posixpath.dirname(rel)
            for name, s in svcs.items():
                if not isinstance(s, dict):
                    continue
                build = s.get("build")
                ctx = build.get("context") if isinstance(build, dict) else build
                ctx_dir = None
                if ctx:
                    ctx_dir = posixpath.normpath(posixpath.join(base_dir, str(ctx).replace("\\", "/")))
                    ctx_dir = "" if ctx_dir == "." else re.sub(r"^(\.\./)+", "", ctx_dir)
                ports = set()
                for p in _as_list(s.get("ports")):
                    ports |= {int(x) for x in re.findall(r"\d{2,5}", str(p).split("/")[0])}
                compose[name] = {"name": name, "file": rel, "ctx": ctx_dir, "image": s.get("image"),
                                 "command": _as_text(s.get("command")) + " " + _as_text(s.get("entrypoint")),
                                 "depends": [str(x) for x in _as_list(s.get("depends_on"))] + [str(x).split(":")[0] for x in _as_list(s.get("links"))],
                                 "ports": ports, "env": _as_text(s.get("environment"))}
        self.compose = compose
        units = []
        claimed = set()
        def cb_for(d):
            """Codebase a build context or Procfile directory belongs to."""
            if d in self.cbs:
                return d
            has_code = any(d == "" or f.startswith(d + "/") for f in self.code)
            if not has_code:
                return None  # e.g. an nginx folder with only config: an image, not code
            best = None
            for r in self.cbs:
                if (r == "" or d.startswith(r + "/")) and (best is None or len(r) > len(best)):
                    best = r
            if best is None:  # context above the code (e.g. ".") with one codebase below it
                below = [r for r in self.cbs if d == "" or r.startswith(d + "/")]
                best = below[0] if len(below) == 1 else None
            return best
        self.cb_for = cb_for
        for name, s in compose.items():
            if s["ctx"] is not None:
                r = cb_for(s["ctx"])
                if r is not None:
                    units.append({"name": name, "cb": r, "compose": name})
                    claimed.add(r)
                    continue
                df = self._dockerfile(s["ctx"])
                img = RE_DOCKER_FROM.findall(df)[-1] if df and RE_DOCKER_FROM.findall(df) else None
                if img:
                    s["image"] = s["image"] or img
            if s["image"]:
                base, key = _image_key(s["image"])
                if key:
                    self.add_res(key, f"service {name} ({s['image']}) in {s['file']}", s["file"])
                    s["res"] = key
                elif base not in techdb.IMAGE_IGNORE:
                    units.append({"name": name, "cb": None, "compose": name, "image": s["image"]})
        for r, cb in self.cbs.items():
            if r in claimed:
                continue
            nm = posixpath.basename(r) if r else self.project
            if cb.get("split_from") is not None:
                parent = posixpath.basename(cb["split_from"]) if cb["split_from"] else self.project
                nm = f"{parent} UI" if posixpath.basename(r).lower() in GENERIC_DIRS else posixpath.basename(r)
            units.append({"name": nm, "cb": r})
        # Procfile processes and implied workers share their codebase
        for rel, text in self.conf.items():
            if posixpath.basename(rel) != "Procfile":
                continue
            r = cb_for(posixpath.dirname(rel))
            for line in text.splitlines():
                m = re.match(r"^\s*([\w-]+)\s*:\s*(.+)$", line)
                if m and m.group(1) not in ("web", "release") and RE_FROM_WORKER.search(m.group(2)) and r is not None:
                    if not any(u.get("cb") == r and u.get("role") == "worker" for u in units):
                        units.append({"name": f"{(posixpath.basename(r) or self.project)}-{m.group(1)}", "cb": r, "role": "worker", "procfile": rel})
        return units

    def _dockerfile(self, d):
        return self.conf.get((d + "/" if d else "") + "Dockerfile", "")

    # -- assemble --
    def run(self):
        self.codebases()
        # which codebases are imported by others (shared libraries)
        cb_of = {}
        for r, cb in self.cbs.items():
            for f in cb["files"]:
                cb_of[f] = r
        self.cb_of = cb_of
        cross = defaultdict(Counter)
        for s, ts in self.adj.items():
            for t in ts:
                a, b = cb_of.get(s), cb_of.get(t)
                if a is not None and b is not None and a != b:
                    cross[a][b] += 1
                    self.cbs[b]["imported"] = True
        for cb in self.cbs.values():
            cb["kind"] = self.kind_of(cb)
        units = self.runtime()
        # implied worker: task consumers inside a server codebase with no worker process declared
        for r, cb in self.cbs.items():
            if cb["consumers"] and cb["kind"] in ("api", "fullstack"):
                if not any(u.get("cb") == r and (u.get("role") == "worker" or RE_FROM_WORKER.search(self.compose.get(u.get("compose"), {}).get("command", ""))) for u in units):
                    units.append({"name": f"{(posixpath.basename(r) or self.project)} worker", "cb": r, "role": "worker", "implied": True})

        out_nodes = []
        unit_by_cb = defaultdict(list)
        used_names = Counter()
        for u in units:
            cb = self.cbs.get(u["cb"]) if u.get("cb") is not None else None
            svc = self.compose.get(u.get("compose")) if u.get("compose") else None
            if cb is None:
                kind = "container"
            elif u.get("role") == "worker" or (svc and RE_FROM_WORKER.search(svc["command"]) and not re.search(r"\b(uvicorn|gunicorn|runserver|npm\s+start|node\s|serve)\b", svc["command"])):
                kind = "worker"
            else:
                kind = cb["kind"]
            if kind == "library":
                continue
            if used_names[u["name"]] or any(x is not u and x["name"] == u["name"] for x in units if x.get("cb") != u.get("cb")):
                d = u.get("cb") or ""
                u["name"] = (posixpath.basename(posixpath.dirname(d)) + "/" if posixpath.dirname(d) else "") + (posixpath.basename(d) or u["name"])
            used_names[u["name"]] += 1
            nid = "u:" + u["name"] + ("" if used_names[u["name"]] == 1 else f"#{used_names[u['name']]}")
            files = cb["files"] if cb else []
            node = {"id": nid, "type": "unit", "kind": kind, "tier": KIND_TIER.get(kind, "service"), "name": u["name"],
                    "kindName": KIND_NAME.get(kind, kind), "sub": self.headline(cb, kind) if cb else str(u.get("image") or ""),
                    "dir": u.get("cb") if cb else None, "files": files, "loc": sum(self.nodes[f]["loc"] for f in files),
                    "layers": dict(cb["layers"]) if cb else {}, "tech": sorted(cb["fw"]) if cb else [],
                    "routes": [], "calls": 0, "tags": [], "evidence": [], "implied": bool(u.get("implied")),
                    "ports": sorted((svc or {}).get("ports") or (cb["ports"] if cb else set()))[:6], "compose": u.get("compose")}
            ev = node["evidence"]
            if svc:
                ev.append({"text": f"docker-compose service \"{svc['name']}\"" + (f" builds {svc['ctx'] or '.'}" if svc.get("ctx") is not None else f" runs image {svc['image']}"), "file": svc["file"]})
                if svc["command"].strip():
                    ev.append({"text": "command: " + svc["command"].strip()[:90], "file": svc["file"]})
            if cb:
                m = [rel for rel in self.conf if posixpath.basename(rel) in techdb.MANIFESTS and self._owner_cb(rel) == u["cb"]]
                if m:
                    ev.append({"text": "manifest " + ", ".join(posixpath.basename(x) for x in m[:3]), "file": m[0]})
                if cb.get("split_from") is not None:
                    ev.append({"text": f"browser code in {cb['dir']}/, served next to the {posixpath.basename(cb['split_from']) or self.project} server code", "file": None})
                n = max(1, sum(cb["layers"].values()))
                top = cb["layers"].most_common(2)
                ev.append({"text": "layer mix from the classifier: " + ", ".join(f"{l} {round(100 * c / n)}%" for l, c in top), "file": None})
                if kind == "worker":
                    src = cb["consumers"][:3]
                    ev.append({"text": "task / consumer definitions" + (" (no separate process declared, so it is implied)" if u.get("implied") else ""), "file": src[0] if src else None})
                if u.get("procfile"):
                    ev.append({"text": "Procfile process", "file": u["procfile"]})
                fwtxt = [x for x in cb["fw"] if x in SERVER_FW | UI_FW | PY_UI]
                if fwtxt:
                    ev.append({"text": "frameworks: " + ", ".join(sorted(fwtxt)[:5]), "file": None})
                node["tags"] = self.tags_for(cb, kind, svc)
                if kind != "worker":
                    node["routes"] = [{**rt, "id": f"{nid} {rt['method']} {rt['path']}"} for rt in cb["routes"]]
                    node["calls"] = len(cb["calls"])
            out_nodes.append(node)
            if cb:
                unit_by_cb[u["cb"]].append(node)
        self.unit_by_cb = unit_by_cb
        self.units = out_nodes

        # resources per unit
        for node in out_nodes:
            if node["dir"] is None:
                continue
            cb = self.cbs[node["dir"]]
            if node["kind"] == "worker":
                files = self.reach(cb["consumers"], cb)
            else:
                files = cb["files"]
            used = {}
            for f in files:
                for key, how in cb["file_res"].get(f, {}).items():
                    used.setdefault(key, (how, f))
            for key, how in cb["conf_res"].items():
                if node["kind"] != "worker" or techdb.RESOURCES.get(key, {}).get("kind") == "queue":
                    used.setdefault(key, (how, None))
            for lib, n in cross.get(node["dir"], {}).items():  # resources used through shared libraries
                lcb = self.cbs.get(lib)
                if lcb and lcb["kind"] == "library":
                    node.setdefault("libraries", []).append(lib)
                    for f in lcb["files"]:
                        for key, how in lcb["file_res"].get(f, {}).items():
                            used.setdefault(key, (f"{how} (via {lib})", f))
            node["_used"] = used
        self.resolve_generic()
        for node in out_nodes:
            for key, (how, f) in node.get("_used", {}).items():
                self.use(node, key, how, f)
        # compose depends_on
        for node in out_nodes:
            svc = self.compose.get(node.get("compose")) if node.get("compose") else None
            if not svc:
                continue
            for d in svc["depends"]:
                ds = self.compose.get(d)
                if not ds:
                    continue
                if ds.get("res"):
                    key = ds["res"]
                    if key in self.res:
                        self.use(node, key, f"depends_on {d}", svc["file"])
                else:
                    t = next((x for x in out_nodes if x.get("compose") == d), None)
                    if t:
                        node.setdefault("_depends", []).append((t["id"], svc["file"]))
            for key, how in self.text_resources(svc["env"]):
                self.use(node, key, f"{how} in the {svc['name']} environment", svc["file"])
        self.http_links()
        for node in out_nodes:
            for t, f in node.pop("_depends", []):
                if not any(L["s"] == node["id"] and L["t"] == t for L in self.links.values()) and \
                   not any(L["s"] == t and L["t"] == node["id"] for L in self.links.values()):
                    self.link(node["id"], t, "depends", "depends on", {"text": "depends_on in compose", "file": f}, unresolved=True)
        self.edges_and_users()
        endpoints = self.endpoint_table()
        self.sub_labels()
        checks = self.checks(endpoints)
        for node in out_nodes:
            node.pop("_used", None)
        res_nodes = []
        for r in self.res.values():
            r["type"] = "resource"
            r["tier"] = RES_TIER.get(r["kind"], "external")
            r["usedBy"] = sorted({L["s"] for L in self.links.values() if L["t"] == r["id"]})
            res_nodes.append(r)
        nodes_out = out_nodes + res_nodes
        if self.users:
            nodes_out.insert(0, self.users)
        libs = [{"dir": r, "files": len(cb["files"]), "usedBy": sorted(n["name"] for n in out_nodes if r in n.get("libraries", []))}
                for r, cb in self.cbs.items() if cb["kind"] == "library"]
        return {
            "nodes": nodes_out,
            "links": list(self.links.values()),
            "endpoints": endpoints,
            "unmatched": self.unmatched[:80],
            "libraries": libs,
            "checks": checks,
            "summary": {
                "units": len(out_nodes), "resources": len(res_nodes), "endpoints": len(endpoints),
                "matchedCalls": self.matched, "totalCalls": self.total_calls, "compose": bool(self.compose),
            },
        }

    def reach(self, starts, cb, depth=6, stop=()):
        allowed = set(cb["files"]) - set(stop)
        seen, q = set(starts), deque((s, 0) for s in starts)
        while q:
            f, d = q.popleft()
            if d >= depth:
                continue
            for t in self.adj.get(f, []):
                if t in allowed and t not in seen:
                    seen.add(t)
                    q.append((t, d + 1))
        return seen

    def resolve_generic(self):
        """'sql' (an ORM with no engine named) becomes the engine if the project names exactly one."""
        engines = set()
        for n in self.units:
            engines |= set(n.get("_used", {})) & SQL_ENGINES
        engines |= set(self.res) & SQL_ENGINES
        for n in self.units:
            used = n.get("_used", {})
            if "sql" in used:
                mine = set(used) & SQL_ENGINES
                if mine:
                    used.pop("sql")
                elif len(engines) == 1:
                    how, f = used.pop("sql")
                    used[next(iter(engines))] = (how + " (engine from project config)", f)
            if "aws" in used and set(used) & {"s3", "sqs", "dynamodb", "cognito"}:
                used.pop("aws")
            q = set(used) & {"celery", "bullmq", "sidekiq", "rq"}
            if q & {"bullmq", "sidekiq"} and "redis" not in used:
                used["redis"] = ("jobs are stored in Redis", None)

    def use(self, node, key, how, f):
        info = techdb.RESOURCES.get(key) or {"kind": "external"}
        kind = info["kind"]
        if kind == "edge":
            self.add_res(key, how + (f" in {f}" if f and f not in how else ""), f)
            return
        r = self.add_res(key, f"{node['name']}: {how}" + (f" ({f})" if f and f not in how else ""), f)
        if kind == "queue":
            cb = self.cbs.get(node["dir"]) if node.get("dir") is not None else None
            if node["kind"] == "worker":
                self.link(node["id"], r["id"], "queue", "consumes", {"text": how, "file": f}, async_=True)
            else:
                lab = "publishes" if (cb and cb["producers"]) else "uses"
                self.link(node["id"], r["id"], "queue", lab, {"text": how, "file": f}, async_=True)
            return
        self.link(node["id"], r["id"], kind, LINK_LABEL.get(kind, "uses"), {"text": how, "file": f})

    # -- HTTP between units --
    def http_links(self):
        self.unmatched, self.matched, self.total_calls = [], 0, 0
        api_units = [n for n in self.units if n["routes"]]
        by_compose = {n["compose"]: n for n in self.units if n.get("compose")}
        by_port = defaultdict(list)
        for n in self.units:
            for p in n["ports"]:
                by_port[p].append(n)
        callers = defaultdict(int)
        for n in self.units:
            if n["dir"] is None or n["kind"] == "worker":
                continue
            cb = self.cbs[n["dir"]]
            proxy_targets = []
            svc = self.compose.get(n.get("compose")) if n.get("compose") else None
            env_targets = [{"host": m.group(1), "port": int(m.group(2)), "file": svc["file"]} for m in RE_PROXY_TARGET.finditer(svc["env"])] if svc else []
            for p in cb.get("proxy", []) + env_targets:
                t = by_compose.get(p["host"]) or next((x for x in by_port.get(p["port"], []) if x is not n), None)
                if t:
                    proxy_targets.append((t, p))
            for c in cb["calls"]:
                self.total_calls += 1
                target = None
                if c["host"]:
                    h = c["host"]
                    if h in by_compose:
                        target = by_compose[h]
                    elif h in ("localhost", "127.0.0.1", "0.0.0.0"):
                        target = next((x for x in by_port.get(c["port"], []) if x is not n), None)
                        if target is None and proxy_targets:
                            target = proxy_targets[0][0]
                    else:
                        self.external_host(n, c)
                        continue
                cands = [target] if target else api_units
                best, score = None, 0
                for u in cands:
                    for rt in u["routes"]:
                        if rt["method"] not in ("*", c["method"]) and c["method"] not in ("*",) and not (c["method"] == "GET" and rt["method"] == "WS"):
                            continue
                        s = match_score(c["path"], rt["path"])
                        if u is n:
                            s -= 0.5  # prefer another unit when a path exists in both
                        if s > score:
                            best, score = (u, rt), s
                ev = {"text": f"{c['method']} {c['raw']}", "file": c["file"], "line": c["line"]}
                if best and score >= 1.5:
                    u, rt = best
                    rt.setdefault("callers", [])
                    if len(rt["callers"]) < 12:
                        rt["callers"].append({"unit": n["id"], "file": c["file"], "line": c["line"]})
                    self.matched += 1
                    if u is not n:
                        self.link(n["id"], u["id"], "http", "HTTP", ev, endpoint=f"{rt['method']} {rt['path']}")
                    continue
                fallback = target or (proxy_targets[0][0] if proxy_targets else None)
                others = [u for u in api_units if u is not n]
                if fallback is None and len(others) == 1 and n["kind"] in ("client", "mobile", "desktop", "fullstack"):
                    fallback = others[0]
                if fallback is not None and fallback is not n:
                    self.link(n["id"], fallback["id"], "http", "HTTP", ev, unresolved=True, endpoint=f"{c['method']} {c['path']} (no matching route)")
                if n["kind"] not in ("client", "mobile", "desktop", "fullstack") and not c["host"]:
                    continue  # a server calling a bare path is usually not an HTTP request we understand
                self.unmatched.append({"unit": n["id"], "method": c["method"], "path": c["path"], "file": c["file"], "line": c["line"]})
            for t, p in proxy_targets:
                if not any(L["s"] == n["id"] and L["t"] == t["id"] for L in self.links.values()):
                    self.link(n["id"], t["id"], "http", "HTTP (configured)", {"text": f"{p['host']}:{p['port']} in {p['file']}", "file": p["file"]}, unresolved=True)

    def external_host(self, n, c):
        h = c["host"]
        key = techdb.API_HOSTS.get(h) or next((k for host, k in techdb.API_HOSTS.items() if h.endswith("." + host)), None)
        if not key:
            if any(h == x or h.endswith("." + x) or (x.endswith(".") and h.startswith(x)) for x in techdb.HOST_IGNORE):
                return
            if "." not in h or sum(1 for r in self.res.values() if r["key"].startswith("host:")) >= 10:
                return
            key = "host:" + h
            if key not in self.res:
                self.res[key] = {"id": "r:" + key, "key": key, "kind": "external", "name": h, "evidence": [], "sub": "external API"}
        r = self.add_res(key, f"{n['name']}: {c['method']} {c['raw']}", c["file"])
        self.link(n["id"], r["id"], r["kind"], LINK_LABEL.get(r["kind"], "HTTPS"), {"text": f"{c['method']} {c['raw']}", "file": c["file"], "line": c["line"]})

    # -- edge proxies and the user actor --
    def edges_and_users(self):
        by_compose = {n["compose"]: n for n in self.units if n.get("compose")}
        by_port = defaultdict(list)
        for n in self.units:
            for p in n["ports"]:
                by_port[p].append(n)
        proxies, statics = defaultdict(set), defaultdict(set)  # edge key -> unit ids
        for rel, text in self.conf.items():
            base = posixpath.basename(rel)
            if base != "Caddyfile" and not base.endswith(".conf"):
                continue
            key = "caddy" if base == "Caddyfile" else "nginx"
            ups = {m.group(1): [(x.group(1), x.group(2)) for x in RE_NGINX_SRV.finditer(m.group(2))] for m in RE_NGINX_UP.finditer(text)}
            targets = []
            for m in RE_NGINX_PROXY.finditer(text):
                targets += ups.get(m.group(1), [(m.group(1), m.group(2))])
            for m in re.finditer(r"reverse_proxy\s+(?:https?://)?([\w.-]+)(?::(\d+))?", text):
                targets.append((m.group(1), m.group(2)))
            serves_files = bool(re.search(r"^\s*(root|try_files|file_server)\b", text, re.M))
            if not targets and not serves_files:
                continue
            self.add_res(key, f"config {rel}", rel)
            for h, port in targets:
                t = by_compose.get(h)
                if t is None and port:
                    t = next(iter(by_port.get(int(port), [])), None)
                if t:
                    proxies[key].add(t["id"])
            if serves_files:
                for n in self.unit_by_cb.get(self._owner_cb(rel), []):
                    if n["kind"] in ("client", "fullstack"):
                        statics[key].add(n["id"])
        # a client image that ends "FROM nginx" is served as static files by that web server
        for r, nodes in self.unit_by_cb.items():
            froms = RE_DOCKER_FROM.findall(self._dockerfile(r))
            if froms:
                base, key = _image_key(froms[-1])
                if key in ("nginx", "caddy") or base == "httpd":
                    key = key or "nginx"
                    for n in nodes:
                        if n["kind"] in ("client", "fullstack"):
                            self.add_res(key, f"{n['name']} image is built FROM {froms[-1]}", (r + "/" if r else "") + "Dockerfile")
                            statics[key].add(n["id"])
        # an edge container in docker-compose proxies the services it depends on
        for name, svc in self.compose.items():
            key = svc.get("res")
            if key and techdb.RESOURCES.get(key, {}).get("kind") == "edge":
                for d in svc["depends"]:
                    t = by_compose.get(d)
                    if t and t["kind"] not in ("client",):
                        proxies[key].add(t["id"])
                    elif t:
                        statics[key].add(t["id"])
        for rel, text in self.conf.items():
            if rel.lower().endswith((".yml", ".yaml")) and re.search(r"^kind:\s*Ingress\b", text, re.M):
                self.add_res("ingress", f"Kubernetes Ingress in {rel}", rel)
                for m in re.finditer(r"name:\s*([\w-]+)\s*\n\s*port:", text):
                    t = by_compose.get(m.group(1)) or next((n for n in self.units if n["name"] == m.group(1)), None)
                    if t:
                        proxies["ingress"].add(t["id"])
            if posixpath.basename(rel) == "serverless.yml" and re.search(r"-\s*(?:http|httpApi)\b", text):
                self.add_res("apigw", f"HTTP events in {rel}", rel)
                for n in self.unit_by_cb.get(self._owner_cb(rel), []):
                    proxies["apigw"].add(n["id"])
        front = {}  # unit id -> the edge in front of it
        for key, ids in list(proxies.items()) + list(statics.items()):
            for t in ids:
                front.setdefault(t, "r:" + key)
        for key, ids in statics.items():
            for t in sorted(ids):
                self.link("r:" + key, t, "edge", "serves", {"text": "static files", "file": None})
        for key, ids in proxies.items():
            for t in sorted(ids):
                self.link("r:" + key, t, "edge", "proxies", {"text": "proxy target", "file": None})
        # client -> service traffic goes through the edge that proxies the service
        merged = {}
        for k, L in self.links.items():
            eid = front.get(L["t"]) if L["kind"] == "http" else None
            if eid and L["t"] in proxies.get(eid[2:], ()) and L["s"] != eid:
                nk = (L["s"], eid, "http")
                M = merged.get(nk)
                if M is None:
                    M = merged[nk] = {**L, "t": eid, "via": [], "evidence": list(L["evidence"]), "endpoints": list(L["endpoints"]), "n": 0}
                M["n"] += L["n"]
                M["via"].append(L["t"])
                M["unresolved"] = M["unresolved"] and L["unresolved"]
                M["evidence"] += [e for e in L["evidence"] if e not in M["evidence"]][:6]
                M["endpoints"] += [e for e in L["endpoints"] if e not in M["endpoints"]]
            else:
                merged[k] = L
        self.links = merged
        self.front = front
        entry = [n for n in self.units if n["kind"] in ("client", "mobile", "desktop", "fullstack")]
        if not entry:
            called = {t for L in self.links.values() if L["kind"] == "http" for t in (L.get("via") or [L["t"]])}
            entry = [n for n in self.units if n["kind"] in ("api", "function") and n["id"] not in called]
        if not entry:
            self.users = None
            return
        self.users = {"id": "users", "type": "actor", "kind": "users", "tier": "actor", "name": "Users",
                      "sub": "browser / app" if any(n["kind"] not in ("api", "function") for n in entry) else "API consumers", "evidence": []}
        done = set()
        for n in entry:  # a browser or mobile client is opened directly; a bare API is reached through its proxy
            tgt = n["id"] if n["kind"] in ("client", "fullstack", "desktop", "mobile") else front.get(n["id"], n["id"])
            if tgt not in done:
                done.add(tgt)
                self.link("users", tgt, "visit", "opens" if n["kind"] in ("client", "fullstack", "desktop", "mobile") else "HTTP", None)

    def tags_for(self, cb, kind, svc):
        tags = []
        r = cb["dir"]
        mine = lambda p: self._owner_cb(p) == r
        bases = {posixpath.basename(p) for p in self.conf if mine(p)}
        root_bases = {posixpath.basename(p) for p in self.conf if "/" not in p}
        if "Dockerfile" in bases or svc:
            tags.append("Docker")
        for fname, tag, kinds in (("vercel.json", "Vercel", ("client", "fullstack")), ("netlify.toml", "Netlify", ("client", "fullstack")),
                                  ("Procfile", "Heroku", None), ("fly.toml", "Fly.io", None), ("render.yaml", "Render", None),
                                  ("wrangler.toml", "Cloudflare", None), ("railway.json", "Railway", None), ("serverless.yml", "Serverless", None)):
            if fname in bases or (fname in root_bases and (kinds is None or kind in kinds)):
                tags.append(tag)
        if any(("k8s/" in p.lower() or "kubernetes/" in p.lower() or p.endswith("Chart.yaml")) for p in self.conf):
            tags.append("Kubernetes")
        if cb["schedule"]:
            tags.append("scheduled jobs")
        return tags

    def endpoint_table(self):
        rows = []
        for n in self.units:
            if n["dir"] is None:
                continue
            cb = self.cbs[n["dir"]]
            route_files = {rt["file"] for rt in n["routes"]}
            for rt in n["routes"]:
                files = self.reach([rt["file"]], cb, stop=route_files - {rt["file"]})  # an app entry point imports every router
                touches = set()
                for f in files:
                    for key in cb["file_res"].get(f, {}):
                        mapped = key
                        if key == "sql":
                            eng = [k for k in n.get("_used", {}) if k in SQL_ENGINES]
                            mapped = eng[0] if eng else "sql"
                        if "r:" + mapped in {r["id"] for r in self.res.values()}:
                            touches.add("r:" + mapped)
                rows.append({"id": rt["id"], "method": rt["method"], "path": rt["path"], "unit": n["id"], "file": rt["file"],
                             "line": rt["line"], "fw": rt["fw"], "callers": rt.get("callers", []), "touches": sorted(touches)})
        rows.sort(key=lambda r: (r["unit"], r["path"], r["method"]))
        return rows[:500]

    def sub_labels(self):
        for r in self.res.values():
            if r["key"] == "celery":
                brokers = [k for k in ("redis", "rabbitmq") if k in self.res]
                r["sub"] = "broker: " + techdb.RESOURCES[brokers[0]]["name"] if brokers else "task queue"
            elif not r["sub"]:
                r["sub"] = {"database": "database", "cache": "cache / key-value", "queue": "message broker", "search": "search index",
                            "storage": "object storage", "edge": "reverse proxy", "auth": "identity provider", "monitoring": "monitoring",
                            "email": "email delivery", "ai": "AI API", "payment": "payments", "external": "external service"}.get(r["kind"], "")
            if r["key"] == "sqlite":
                r["sub"] = "embedded database file"
            elif r["key"] == "faiss":
                r["sub"] = "in-process index"
        for L in self.links.values():
            if L["kind"] == "http":
                eps = [e for e in L["endpoints"] if "no matching" not in e]
                L["label"] = f"HTTP · {len(eps)} endpoint{'s' if len(eps) != 1 else ''}" if eps else L["label"]

    # -- design review --
    def checks(self, endpoints):
        out = []
        add = lambda level, title, detail, refs=(), items=(): out.append({"level": level, "title": title, "detail": detail, "refs": list(refs), "items": list(items)[:20]})
        units = {n["id"]: n for n in self.units}
        res_users = defaultdict(set)
        for L in self.links.values():
            if L["t"].startswith("r:") and L["s"] in units:
                res_users[L["t"]].add(L["s"])
        if self.secrets:
            add("warn", "Secrets in the code", "Values that look like real keys or passwords are committed. Move them to environment variables or a secret manager and rotate them.",
                items=[{"text": s["text"], "file": s["file"], "line": s["line"]} for s in self.secrets])
        for rid, us in res_users.items():
            r = next((x for x in self.res.values() if x["id"] == rid), None)
            if not r or r["kind"] != "database" or r["key"] in ("sqlite", "faiss", "h2"):
                continue
            cbs = {units[u]["dir"] for u in us if units[u]["kind"] != "worker"}
            if len(cbs) >= 2:
                add("warn", f"{r['name']} is shared by {len(cbs)} services", "Services that share one database are coupled through its schema. Give each service its own tables or database, or put one service in charge of the data.",
                    refs=[rid, *sorted(us)])
        for u in units.values():
            if u["kind"] in ("client", "mobile", "desktop"):
                direct = [L for L in self.links.values() if L["s"] == u["id"] and L["kind"] in ("database", "cache", "search")]
                direct = [L for L in direct if not any(k in L["t"] for k in BAAS) and not (u["kind"] in ("mobile", "desktop") and L["t"] == "r:sqlite")]
                if direct:
                    add("warn", f"{u['name']} talks to a data store directly", "Client code should go through an API. Direct database access exposes credentials and skips validation.",
                        refs=[u["id"], *[L["t"] for L in direct]])
        for u in units.values():
            if u["kind"] in ("api", "fullstack", "function") and len(u["routes"]) >= 3 and u["dir"] is not None:
                cb = self.cbs[u["dir"]]
                if not cb["auth"] and not any(c == "Auth" for c in cb["fw"].values()) and not any(L["s"] == u["id"] and L["kind"] == "auth" for L in self.links.values()):
                    add("warn", f"No authentication found in {u['name']}", f"{len(u['routes'])} endpoints and no auth library, token check or session handling. Fine for internal tools; otherwise protect the endpoints.", refs=[u["id"]])
        # long synchronous chains
        g = defaultdict(set)
        for L in self.links.values():
            if L["kind"] == "http":
                for t in (L.get("via") or [L["t"]]):
                    g[L["s"]].add(t)
        best = []
        def dfs(v, path):
            nonlocal best
            if len(path) > len(best):
                best = list(path)
            for w in g.get(v, ()):
                if w not in path and w in units:
                    dfs(w, path + [w])
        for v in list(g):
            dfs(v, [v])
        if len(best) >= 4:
            add("warn", f"Synchronous call chain of {len(best) - 1} hops", "Each hop adds latency and a failure point. Consider caching, merging services, or making some steps asynchronous.", refs=best)
        has_queue = any(r["kind"] == "queue" for r in self.res.values())
        slow = [L for L in self.links.values() if L["s"] in units and units[L["s"]]["kind"] in ("api", "fullstack") and L["kind"] in ("email", "ai", "payment")]
        if slow and not has_queue:
            names = sorted({next(r["name"] for r in self.res.values() if r["id"] == L["t"]) for L in slow})
            add("info", "Slow external calls inside requests", f"{', '.join(names)} run in the request path and there is no job queue. Moving them to a background worker keeps responses fast and lets you retry failures.",
                refs=sorted({L["s"] for L in slow} | {L["t"] for L in slow}))
        dbs = [r for r in self.res.values() if r["kind"] == "database" and r["key"] != "sqlite"]
        big = [u for u in units.values() if len(u["routes"]) >= 10]
        if dbs and big and not any(r["kind"] == "cache" for r in self.res.values()):
            add("info", "No cache layer", "Every read goes to the database. A cache such as Redis in front of frequent reads cuts load and latency.", refs=[big[0]["id"], dbs[0]["id"]])
        if self.unmatched:
            add("warn", f"{len(self.unmatched)} client call{'s' if len(self.unmatched) != 1 else ''} without a matching route",
                "These requests do not match any route found in the code. They may be typos, routes built at runtime, or a service that lives outside this repository.",
                refs=sorted({c["unit"] for c in self.unmatched}), items=[{"text": f"{c['method']} {c['path']}", "file": c["file"], "line": c["line"]} for c in self.unmatched])
        if any(u["kind"] in ("client", "mobile", "desktop", "fullstack") for u in units.values()):
            unused = [e for e in endpoints if not e["callers"] and not RE_HEALTH.search(e["path"]) and "webhook" not in e["path"] and e["method"] != "WS"]
            if unused and len(unused) < len(endpoints):
                add("info", f"{len(unused)} route{'s' if len(unused) != 1 else ''} not called by any client here", "Possibly used by other systems, or dead code.",
                    refs=sorted({e["unit"] for e in unused}), items=[{"text": f"{e['method']} {e['path']}", "file": e["file"], "line": e["line"]} for e in unused])
        apis = [u for u in units.values() if u["kind"] in ("api", "fullstack") and u["routes"]]
        no_health = [u for u in apis if not any(RE_HEALTH.search(rt["path"]) for rt in u["routes"])]
        if no_health:
            add("info", "No health-check endpoint", f"{', '.join(u['name'] for u in no_health)} has no /health or /ping route. Load balancers and orchestrators use one to restart failed instances.", refs=[u["id"] for u in no_health])
        elif apis:
            add("good", "Health-check endpoints present", "Load balancers and orchestrators can probe the services.", refs=[u["id"] for u in apis])
        publics = [u for u in apis if any(L["kind"] == "http" and u["id"] in (L.get("via") or [L["t"]]) for L in self.links.values())]
        if len(publics) >= 2 and not any(r["kind"] == "edge" for r in self.res.values()):
            add("info", "Clients call several services directly", "A reverse proxy or API gateway gives clients one address and a single place for TLS, auth and rate limits.", refs=[u["id"] for u in publics])
        if any("Docker" in u["tags"] for u in units.values()):
            add("good", "Containerized", "Dockerfiles or docker-compose describe how the services run.", refs=[u["id"] for u in units.values() if "Docker" in u["tags"]])
        if has_queue:
            add("good", "Background work goes through a queue", "Slow or retryable work runs outside the request path.", refs=[r["id"] for r in self.res.values() if r["kind"] == "queue"])
        if any(p.startswith(".github/workflows/") or posixpath.basename(p) in (".gitlab-ci.yml", "Jenkinsfile") for p in self.others):
            add("good", "CI pipeline configured", "Builds and tests run automatically on changes.")
        if any(re.search(r"(^|/)(migrations|alembic|db/migrate|prisma/migrations)/", p) for p in list(self.code) + list(self.others)):
            add("good", "Database migrations tracked", "Schema changes are versioned with the code.")
        order = {"warn": 0, "info": 1, "good": 2}
        out.sort(key=lambda c: order[c["level"]])
        return out


def build(root, files, others, contents, nodes, edges, reader, project_name):
    return _Builder(root, files, others, contents, nodes, edges, reader, project_name).run()
