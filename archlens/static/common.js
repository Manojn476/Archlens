// Shared constants and helpers.
const LAYERS = {
  config:  { name: 'Config & bootstrap', short: 'Config',   color: '#f472b6' },
  ui:      { name: 'Presentation / UI',  short: 'UI',       color: '#60a5fa' },
  api:     { name: 'API / routes',       short: 'API',      color: '#a78bfa' },
  service: { name: 'Business logic',     short: 'Service',  color: '#34d399' },
  data:    { name: 'Data & persistence', short: 'Data',     color: '#fbbf24' },
  util:    { name: 'Shared utilities',   short: 'Util',     color: '#22d3ee' },
  test:    { name: 'Tests',              short: 'Tests',    color: '#94a3b8' },
};
// top-to-bottom order of the layered views: entry points first, then the request path downwards
const ORDER = ['config', 'ui', 'api', 'service', 'data', 'util', 'test'];

// ---- themes ---------------------------------------------------------------
// Layer colors are deeper in the light theme so they keep contrast on white.
const PALETTES = {
  dark:  { config: '#f472b6', ui: '#60a5fa', api: '#a78bfa', service: '#34d399', data: '#fbbf24', util: '#22d3ee', test: '#94a3b8' },
  light: { config: '#db2777', ui: '#2563eb', api: '#7c3aed', service: '#059669', data: '#d97706', util: '#0891b2', test: '#64748b' },
};
// colors the SVG and canvas need (CSS uses the variables in style.css)
const THEMES = {
  dark: {
    bg: '#0a0e16', box: '#111a28', boxHover: '#16233a', text: '#e6eaf2', muted: '#8b97ab',
    extFill: '#0f1520', extStroke: '#475569', extText: '#cbd5e1', extEdge: '#64748b',
    nodeBase: '#0d1422', labelRgb: '226,232,240', violation: '#f87171', bandAlpha: 0.05,
    accentRgb: '124,156,255', badRgb: '248,113,113', cellInk: '#0b1020', cellText: '#cbd5e1',
  },
  light: {
    bg: '#f7f8fb', box: '#ffffff', boxHover: '#eef3ff', text: '#0f172a', muted: '#5b6475',
    extFill: '#ffffff', extStroke: '#94a3b8', extText: '#334155', extEdge: '#94a3b8',
    nodeBase: '#ffffff', labelRgb: '15,23,42', violation: '#dc2626', bandAlpha: 0.06,
    accentRgb: '79,107,237', badRgb: '220,38,38', cellInk: '#ffffff', cellText: '#334155',
  },
};
// system design view: one color per family of box
const SYS_PALETTES = {
  dark:  { users: '#cbd5e1', client: '#60a5fa', service: '#34d399', worker: '#2dd4bf', edge: '#a78bfa', database: '#fbbf24',
           cache: '#fb7185', queue: '#f472b6', search: '#22d3ee', storage: '#fb923c', external: '#94a3b8' },
  light: { users: '#475569', client: '#2563eb', service: '#059669', worker: '#0d9488', edge: '#7c3aed', database: '#d97706',
           cache: '#e11d48', queue: '#db2777', search: '#0891b2', storage: '#ea580c', external: '#64748b' },
};
let THEME = THEMES.dark;
let SYS = SYS_PALETTES.dark;
function applyTheme(name) {
  if (!THEMES[name]) name = 'dark';
  THEME = THEMES[name];
  SYS = SYS_PALETTES[name];
  for (const k in LAYERS) LAYERS[k].color = PALETTES[name][k];
  document.documentElement.dataset.theme = name;
  localStorage.setItem('archlens.theme', name);
  return name;
}
applyTheme(localStorage.getItem('archlens.theme') ||
  (window.matchMedia && matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'));

const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmt = n => n >= 10000 ? (n / 1000).toFixed(n >= 100000 ? 0 : 1) + 'k' : n.toLocaleString();
const pct = x => Math.round(x * 100) + '%';
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const rgba = (hex, a) => {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
};
function mulberry32(seed) {
  return function () {
    seed |= 0; seed = seed + 0x6D2B79F5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}
function compLabel(comp) {
  if (comp === '(root)') return 'root';
  const parts = comp.split('/');
  return parts.length > 2 ? '…/' + parts.slice(-2).join('/') : comp;
}

// family of a system-design box: picks its color, shape and icon
function sysFamily(n) {
  if (n.type === 'actor') return 'users';
  if (n.type === 'unit') return n.kind === 'worker' ? 'worker' : ['client', 'mobile', 'desktop', 'fullstack'].includes(n.kind) ? 'client' : 'service';
  return SYS[n.kind] ? n.kind : 'external';
}
const sysColor = n => SYS[sysFamily(n)];

// fetch() that explains a missing server instead of the browser's bare "Failed to fetch".
async function reachServer(url, opts) {
  try {
    return await fetch(url, opts);
  } catch {
    throw new Error(location.protocol === 'file:'
      ? 'ArchLens is open as a file, so it cannot reach its server. Run “python archlens/server.py” and open the address it prints.'
      : 'Could not reach the ArchLens server: it stopped or restarted before answering (on a small host a very large upload can cause that). Check that it is running, reload the page and try again.');
  }
}

function downloadBlob(name, blob) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

// serialize an SVG element (without hover / selection state) and download it as SVG or a 2x PNG
// draw at natural size, or scaled down (never up) so the whole drawing fits its scroll container
function sizeSvg(svg, W, H, fit) {
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const wrap = svg.parentElement;
  const k = fit && wrap.clientWidth ? Math.min(1, (wrap.clientWidth - 2) / W, (wrap.clientHeight - 2) / H) : 1;
  svg.setAttribute('width', Math.floor(W * k));
  svg.setAttribute('height', Math.floor(H * k));
  svg.classList.toggle('fitted', k < 1);
}

function svgMarkup(svg, strip = '') {
  const clone = svg.cloneNode(true);
  const vb = (svg.getAttribute('viewBox') || '').split(' ');  // export at full size, whatever the zoom on screen
  if (vb.length === 4) { clone.setAttribute('width', vb[2]); clone.setAttribute('height', vb[3]); }
  clone.classList.remove('fitted');
  clone.classList.remove('dim', 'tracing');
  clone.querySelectorAll('.hl,.sel,.seen').forEach(n => n.classList.remove('hl', 'sel', 'seen'));
  if (strip) clone.querySelectorAll(strip).forEach(n => n.remove());
  return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(clone);
}
function downloadSvgAsPng(markup, w, h, name) {
  const img = new Image();
  const url = URL.createObjectURL(new Blob([markup], { type: 'image/svg+xml' }));
  img.onload = () => {
    const scale = 2, c = document.createElement('canvas');
    c.width = w * scale; c.height = h * scale;
    const g = c.getContext('2d');
    g.scale(scale, scale);
    g.drawImage(img, 0, 0);
    URL.revokeObjectURL(url);
    c.toBlob(b => downloadBlob(name, b), 'image/png');
  };
  img.src = url;
}
