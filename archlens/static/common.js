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
let THEME = THEMES.dark;
function applyTheme(name) {
  if (!THEMES[name]) name = 'dark';
  THEME = THEMES[name];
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
