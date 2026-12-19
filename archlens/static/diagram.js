// Static layered architecture diagram (SVG).
// Columns are layers (left to right), boxes are components inside a layer, arrows are aggregated imports.
const Diagram = (() => {
  const VGAP = 18, COLGAP = 56, PAD = 16, TOP = 92, HEAD = 58, BOXH = 58;
  const NS = 'http://www.w3.org/2000/svg';
  let ctx = null; // { svg, data, opts, onSelect, L }

  const textW = (s, px) => s.length * px;

  function layout(data, opts, containerW) {
    const cols = ORDER.filter(l => data.boxes.some(b => b.layer === l) && (opts.tests || l !== 'test'));
    const boxes = data.boxes.filter(b => cols.includes(b.layer)).map(b => {
      const label = compLabel(b.comp);
      return { ...b, label, col: cols.indexOf(b.layer), w: clamp(textW(label, 7.6) + 44, 150, 250), h: BOXH };
    });
    const byId = Object.fromEntries(boxes.map(b => [b.id, b]));
    const edges = data.boxEdges.filter(e => byId[e.s] && byId[e.t]);
    const nb = {};
    edges.forEach(e => { (nb[e.s] ||= []).push(e.t); (nb[e.t] ||= []).push(e.s); });

    let ext = [];
    const extLinks = [];
    if (opts.external) {
      ext = data.externals.slice(0, 14).map(e => ({ ...e, id: 'ext:' + e.name, w: textW(e.name, 7) + 30, h: 30 }));
      const extIds = new Set(ext.map(e => e.name));
      boxes.forEach(b => Object.entries(b.externals || {}).forEach(([name, n]) => {
        if (extIds.has(name)) extLinks.push({ s: b.id, t: 'ext:' + name, n });
      }));
    }
    const byCol = cols.map((_, i) => boxes.filter(b => b.col === i).sort((a, b) => a.comp.localeCompare(b.comp)));

    // column widths and positions; external packages get a last column of their own
    const colW = byCol.map(c => Math.max(160, ...c.map(b => b.w)) + 2 * PAD);
    if (ext.length) colW.push(Math.max(150, ...ext.map(e => e.w)) + 2 * PAD);
    const gap = COLGAP;
    const colX = [];
    let cx = 14;
    colW.forEach((w, i) => { colX[i] = cx; cx += w + gap; });
    boxes.forEach(b => { b.w = colW[b.col] - 2 * PAD; b.x = colX[b.col] + PAD; });

    // vertical order inside each column (barycenter sweeps, Sugiyama-style, to reduce crossings)
    const Y0 = TOP + HEAD;
    const colH = (c, g = VGAP) => c.reduce((s, b) => s + b.h, 0) + g * Math.max(0, c.length - 1);
    const innerH = Math.max(...byCol.map(c => colH(c)), ext.length ? colH(ext, 10) : 0, 200);
    const pack = (c, g = VGAP) => { let y = Y0 + (innerH - colH(c, g)) / 2; c.forEach(b => { b.y = y; y += b.h + g; }); };
    byCol.forEach(c => pack(c));
    for (let it = 0; it < 8; it++) {
      (it % 2 ? [...byCol].reverse() : byCol).forEach(c => {
        c.forEach(b => {
          const ns = nb[b.id];
          b.bc = ns ? ns.reduce((s, id) => s + byId[id].y + byId[id].h / 2, 0) / ns.length : b.y + b.h / 2;
        });
        c.sort((a, b) => a.bc - b.bc);
        pack(c);
      });
    }
    if (ext.length) {
      const ec = colW.length - 1;
      ext.forEach(e => {
        const ls = extLinks.filter(l => l.t === e.id);
        e.bc = ls.length ? ls.reduce((s, l) => s + byId[l.s].y + byId[l.s].h / 2, 0) / ls.length : 0;
        e.x = colX[ec] + (colW[ec] - e.w) / 2;
      });
      ext.sort((a, b) => a.bc - b.bc);
      pack(ext, 10);
    }
    return {
      cols, colX, colW, boxes, byId, edges, ext, extLinks,
      W: Math.max(cx - gap + 14, 560),
      H: Y0 + innerH + 30,
    };
  }

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  function anchors(L) {
    // spread the attachment points of several edges on one box side
    const slots = {};
    const add = (id, side, key, y) => ((slots[id + side] ||= []).push({ key, y }));
    const all = [...L.edges.map(e => ({ ...e, ext: false })), ...L.extLinks.map(e => ({ ...e, ext: true }))];
    all.forEach((e, i) => {
      const s = L.byId[e.s], t = e.ext ? L.ext.find(x => x.id === e.t) : L.byId[e.t];
      e.src = s; e.dst = t; e.key = i;
      e.dir = e.ext || t.col > s.col ? 'right' : t.col === s.col ? 'same' : 'left';
      add(s.id, e.dir === 'left' ? 'L' : 'R', i, t.y + t.h / 2);
      add(t.id, e.dir === 'right' ? 'L' : 'R', i, s.y + s.h / 2);
    });
    const pos = {};
    for (const k in slots) {
      const list = slots[k].sort((a, b) => a.y - b.y);
      list.forEach((it, j) => { pos[k + ':' + it.key] = ((j + 1) / (list.length + 1) - 0.5) * 0.7; });
    }
    return { all, pos };
  }

  function render(svg, data, opts, onSelect) {
    const wrap = svg.parentElement;
    const L = layout(data, opts, wrap.clientWidth || 1200);
    ctx = { svg, data, opts, onSelect, L };
    svg.innerHTML = '';
    sizeSvg(svg, L.W, L.H, opts.fit);
    const font = 'Inter, Segoe UI, system-ui, sans-serif';
    el('style', {}, svg).textContent = `
      text { font-family: ${font}; }
      .edge { fill: none; stroke-opacity: .55; transition: stroke-opacity .15s; }
      .edge.v { stroke-dasharray: 6 4; }
      .edge.x { stroke-opacity: .28; stroke-dasharray: 2 4; }
      .box { cursor: pointer; transition: opacity .15s; }
      .box .bg { fill: ${THEME.box}; stroke-width: 1.4; }
      .box:hover .bg, .box.sel .bg { fill: ${THEME.boxHover}; stroke-width: 2.4; }
      .ext { cursor: pointer; transition: opacity .15s; }
      svg.dim .edge { stroke-opacity: .07; }
      svg.dim .box, svg.dim .ext { opacity: .28; }
      svg.dim .edge.hl { stroke-opacity: .95; }
      svg.dim .box.hl, svg.dim .ext.hl { opacity: 1; }`;
    const defs = el('defs', {}, svg);
    const marker = color => {
      const id = 'm' + color.replace('#', '');
      if (!defs.querySelector('#' + id)) {
        const m = el('marker', { id, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 9, markerHeight: 9, orient: 'auto-start-reverse', markerUnits: 'userSpaceOnUse' }, defs);
        el('path', { d: 'M0,1 L10,5 L0,9 z', fill: color }, m);
      }
      return `url(#${id})`;
    };
    el('rect', { x: 0, y: 0, width: L.W, height: L.H, fill: THEME.bg }, svg);

    // header
    const p = data.project;
    el('text', { x: 24, y: 34, fill: THEME.text, 'font-size': 19, 'font-weight': 700 }, svg).textContent = p.name + ' · architecture';
    el('text', { x: 24, y: 56, fill: THEME.muted, 'font-size': 12.5 }, svg).textContent =
      `${p.files} files · ${fmt(p.loc)} lines · ${p.edges} internal imports · layers assigned by a trained Naive Bayes classifier`;
    const lg = el('g', { transform: 'translate(24, 66)' }, svg);  // under the subtitle: wide drawings scroll sideways
    el('path', { d: 'M0,6 L34,6', stroke: THEME.muted, 'stroke-width': 2, 'marker-end': marker(THEME.muted), class: 'edge' }, lg);
    el('text', { x: 42, y: 10, fill: THEME.muted, 'font-size': 11.5 }, lg).textContent = 'depends on';
    el('path', { d: 'M120,6 L154,6', stroke: THEME.violation, 'stroke-width': 2, 'stroke-dasharray': '6 4', 'marker-end': marker(THEME.violation), fill: 'none' }, lg);
    el('text', { x: 162, y: 10, fill: THEME.muted, 'font-size': 11.5 }, lg).textContent = 'upward (layer violation)';

    // layer columns
    L.cols.forEach((layer, i) => {
      const x = L.colX[i], w = L.colW[i], c = LAYERS[layer].color, info = data.layers[layer] || { files: 0, loc: 0 };
      el('rect', { x, y: TOP, width: w, height: L.H - TOP - 14, rx: 14, fill: rgba(c, 0.045), stroke: rgba(c, 0.16) }, svg);
      el('rect', { x: x + 14, y: TOP, width: w - 28, height: 4, rx: 2, fill: c }, svg);
      el('text', { x: x + PAD, y: TOP + 27, fill: c, 'font-size': 13.5, 'font-weight': 650 }, svg).textContent = LAYERS[layer].name;
      el('text', { x: x + PAD, y: TOP + 45, fill: THEME.muted, 'font-size': 11.5 }, svg).textContent = `${info.files} files · ${fmt(info.loc)} lines`;
    });
    if (L.ext.length) {
      const i = L.colW.length - 1, x = L.colX[i];
      el('rect', { x, y: TOP, width: L.colW[i], height: L.H - TOP - 14, rx: 14, fill: 'none', stroke: THEME.extStroke, 'stroke-opacity': 0.5, 'stroke-dasharray': '4 4' }, svg);
      el('text', { x: x + PAD, y: TOP + 27, fill: THEME.muted, 'font-size': 13, 'font-weight': 600 }, svg).textContent = 'External packages';
      el('text', { x: x + PAD, y: TOP + 45, fill: THEME.muted, 'font-size': 11.5 }, svg).textContent = `${L.ext.length} most imported`;
    }

    // edges
    const { all, pos } = anchors(L);
    const eg = el('g', {}, svg);
    all.forEach(e => {
      const s = e.src, t = e.dst;
      const so = pos[s.id + (e.dir === 'left' ? 'L' : 'R') + ':' + e.key] || 0;
      const to = pos[t.id + (e.dir === 'right' ? 'L' : 'R') + ':' + e.key] || 0;
      const y1 = s.y + s.h / 2 + so * s.h, y2 = t.y + t.h / 2 + to * t.h;
      let d;
      if (e.dir === 'right') {
        const x1 = s.x + s.w, x2 = t.x - 2, dx = Math.max(26, (x2 - x1) / 2);
        d = `M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}`;
      } else if (e.dir === 'left') {
        const x1 = s.x, x2 = t.x + t.w + 2, dx = Math.max(26, (x1 - x2) / 2);
        d = `M${x1},${y1} C${x1 - dx},${y1} ${x2 + dx},${y2} ${x2},${y2}`;
      } else {  // same layer: loop out to the right of the column
        const x = s.x + s.w, lift = 28 + Math.min(40, Math.abs(y2 - y1) * 0.15);
        d = `M${x},${y1} C${x + lift},${y1} ${x + lift},${y2} ${x + 2},${y2}`;
      }
      const color = e.v ? THEME.violation : e.ext ? THEME.extEdge : LAYERS[s.layer].color;
      const path = el('path', {
        d, stroke: color, 'stroke-width': (1.2 + Math.log2(e.n) * 1.1).toFixed(2), 'marker-end': marker(color),
        class: 'edge' + (e.v ? ' v' : '') + (e.ext ? ' x' : ''), 'data-s': s.id, 'data-t': t.id,
      }, eg);
      el('title', {}, path).textContent = `${s.label} (${LAYERS[s.layer].short}) → ${t.label || t.name}${t.layer ? ' (' + LAYERS[t.layer].short + ')' : ''}: ${e.n} import${e.n > 1 ? 's' : ''}${e.v ? ' · upward dependency' : ''}`;
    });

    // boxes
    const bg = el('g', {}, svg);
    L.boxes.forEach(b => {
      const c = LAYERS[b.layer].color;
      const g = el('g', { class: 'box', transform: `translate(${b.x},${b.y})`, 'data-id': b.id }, bg);
      el('rect', { class: 'bg', width: b.w, height: b.h, rx: 10, stroke: c }, g);
      el('rect', { x: 0, y: 10, width: 3.5, height: b.h - 20, rx: 1.75, fill: c }, g);
      el('text', { x: 16, y: 25, fill: THEME.text, 'font-size': 13, 'font-weight': 600 }, g).textContent = b.label;
      el('text', { x: 16, y: 44, fill: THEME.muted, 'font-size': 11.5 }, g).textContent =
        `${b.files.length} file${b.files.length > 1 ? 's' : ''} · ${fmt(b.loc)} lines`;
      el('title', {}, g).textContent = `${b.comp} · ${LAYERS[b.layer].name}\n${b.files.slice(0, 12).join('\n')}${b.files.length > 12 ? '\n…' : ''}`;
      g.addEventListener('mouseenter', () => focus(b.id));
      g.addEventListener('mouseleave', () => focus(null));
      g.addEventListener('click', ev => { ev.stopPropagation(); onSelect({ type: 'box', id: b.id }); });
    });
    L.ext.forEach(e => {
      const g = el('g', { class: 'ext', transform: `translate(${e.x},${e.y})`, 'data-id': e.id }, bg);
      el('rect', { width: e.w, height: e.h, rx: 15, fill: THEME.extFill, stroke: THEME.extStroke, 'stroke-dasharray': '3 3' }, g);
      el('text', { x: e.w / 2, y: 19.5, fill: THEME.extText, 'font-size': 12, 'text-anchor': 'middle', 'font-family': 'Cascadia Code, Consolas, monospace' }, g).textContent = e.name;
      el('title', {}, g).textContent = `${e.name}${e.tech ? ' (' + e.tech + ')' : ''}: imported by ${e.count} file${e.count > 1 ? 's' : ''}`;
      g.addEventListener('mouseenter', () => focus(e.id));
      g.addEventListener('mouseleave', () => focus(null));
    });
    svg.onclick = () => onSelect(null);
    if (ctx.selected) select(ctx.selected);
  }

  function focus(id) {
    if (!ctx) return;
    const svg = ctx.svg;
    svg.querySelectorAll('.hl').forEach(n => n.classList.remove('hl'));
    if (!id) { svg.classList.remove('dim'); return; }
    svg.classList.add('dim');
    svg.querySelector(`[data-id="${CSS.escape(id)}"]`)?.classList.add('hl');
    svg.querySelectorAll('.edge').forEach(p => {
      if (p.dataset.s === id || p.dataset.t === id) {
        p.classList.add('hl');
        const other = p.dataset.s === id ? p.dataset.t : p.dataset.s;
        svg.querySelector(`[data-id="${CSS.escape(other)}"]`)?.classList.add('hl');
      }
    });
  }

  function select(boxId) {
    if (!ctx) return;
    ctx.selected = boxId;
    ctx.svg.querySelectorAll('.box.sel').forEach(n => n.classList.remove('sel'));
    if (boxId) ctx.svg.querySelector(`.box[data-id="${CSS.escape(boxId)}"]`)?.classList.add('sel');
  }

  function exportSvg() {
    if (!ctx) return;
    downloadBlob(ctx.data.project.name + '-architecture.svg', new Blob([svgMarkup(ctx.svg)], { type: 'image/svg+xml' }));
  }

  function exportPng() {
    if (ctx) downloadSvgAsPng(svgMarkup(ctx.svg), ctx.L.W, ctx.L.H, ctx.data.project.name + '-architecture.png');
  }

  return { render, select, exportSvg, exportPng };
})();
