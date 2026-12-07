// Static layered architecture diagram (SVG).
// Rows are layers, boxes are components inside a layer, arrows are aggregated imports.
const Diagram = (() => {
  const GAP = 22, ROWH = 128, LEFT = 210, TOP = 86, BOXH = 58;
  const NS = 'http://www.w3.org/2000/svg';
  let ctx = null; // { svg, data, opts, onSelect, L }

  const textW = (s, px) => s.length * px;

  function layout(data, opts, containerW) {
    const rows = ORDER.filter(l => data.boxes.some(b => b.layer === l) && (opts.tests || l !== 'test'));
    const boxes = data.boxes.filter(b => rows.includes(b.layer)).map(b => {
      const label = compLabel(b.comp);
      return { ...b, label, row: rows.indexOf(b.layer), w: clamp(textW(label, 7.6) + 44, 150, 260), h: BOXH };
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
    const byRow = rows.map((_, i) => boxes.filter(b => b.row === i).sort((a, b) => a.comp.localeCompare(b.comp)));
    const rowW = r => r.reduce((s, b) => s + b.w, 0) + GAP * Math.max(0, r.length - 1);
    const innerW = Math.max(containerW - LEFT - 40, ...byRow.map(rowW), 300);
    const pack = row => { let x = LEFT + (innerW - rowW(row)) / 2; row.forEach(b => { b.x = x; x += b.w + GAP; }); };
    byRow.forEach(pack);
    // barycenter sweeps (Sugiyama-style) to reduce edge crossings
    for (let it = 0; it < 8; it++) {
      const seq = it % 2 ? [...byRow].reverse() : byRow;
      seq.forEach(row => {
        row.forEach(b => {
          const ns = nb[b.id];
          b.bc = ns ? ns.reduce((s, id) => s + byId[id].x + byId[id].w / 2, 0) / ns.length : b.x + b.w / 2;
        });
        row.sort((a, b) => a.bc - b.bc);
        pack(row);
      });
    }
    const rowY = i => TOP + i * ROWH;
    boxes.forEach(b => { b.y = rowY(b.row) + (ROWH - BOXH) / 2; });
    const extY = TOP + rows.length * ROWH + 26;
    if (ext.length) {
      ext.forEach(e => {
        const ls = extLinks.filter(l => l.t === e.id);
        e.bc = ls.length ? ls.reduce((s, l) => s + byId[l.s].x + byId[l.s].w / 2, 0) / ls.length : 0;
      });
      ext.sort((a, b) => a.bc - b.bc);
      // wrap pills into as many rows as needed to fit the width
      const extRows = [[]];
      ext.forEach(e => {
        const cur = extRows[extRows.length - 1];
        if (cur.length && rowW([...cur, e]) > innerW) extRows.push([e]); else cur.push(e);
      });
      extRows.forEach((r, i) => { pack(r); r.forEach(e => { e.y = extY + i * 42; }); });
      ext.extRows = extRows.length;
    }
    return {
      rows, boxes, byId, edges, ext, extLinks, rowY, extY,
      W: LEFT + innerW + 40,
      H: TOP + rows.length * ROWH + (ext.length ? 50 + ext.extRows * 42 : 20),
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
    const add = (id, side, key, x) => ((slots[id + side] ||= []).push({ key, x }));
    const all = [...L.edges.map(e => ({ ...e, ext: false })), ...L.extLinks.map(e => ({ ...e, ext: true }))];
    all.forEach((e, i) => {
      const s = L.byId[e.s], t = e.ext ? L.ext.find(x => x.id === e.t) : L.byId[e.t];
      e.src = s; e.dst = t; e.key = i;
      const down = e.ext || t.row > s.row;
      const same = !e.ext && t.row === s.row;
      e.dir = same ? 'same' : down ? 'down' : 'up';
      add(s.id, e.dir === 'down' ? 'B' : 'T', i, t.x + t.w / 2);
      add(t.id, e.dir === 'down' ? 'T' : (e.dir === 'same' ? 'T' : 'B'), i, s.x + s.w / 2);
    });
    const pos = {};
    for (const k in slots) {
      const list = slots[k].sort((a, b) => a.x - b.x);
      list.forEach((it, j) => { pos[k + ':' + it.key] = ((j + 1) / (list.length + 1) - 0.5) * 0.7; });
    }
    return { all, pos };
  }

  function render(svg, data, opts, onSelect) {
    const wrap = svg.parentElement;
    const L = layout(data, opts, wrap.clientWidth || 1200);
    ctx = { svg, data, opts, onSelect, L };
    svg.innerHTML = '';
    svg.setAttribute('width', L.W);
    svg.setAttribute('height', L.H);
    svg.setAttribute('viewBox', `0 0 ${L.W} ${L.H}`);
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
    const lg = el('g', { transform: `translate(${L.W - 330}, 28)` }, svg);
    el('path', { d: 'M0,6 L34,6', stroke: THEME.muted, 'stroke-width': 2, 'marker-end': marker(THEME.muted), class: 'edge' }, lg);
    el('text', { x: 42, y: 10, fill: THEME.muted, 'font-size': 11.5 }, lg).textContent = 'depends on';
    el('path', { d: 'M120,6 L154,6', stroke: THEME.violation, 'stroke-width': 2, 'stroke-dasharray': '6 4', 'marker-end': marker(THEME.violation), fill: 'none' }, lg);
    el('text', { x: 162, y: 10, fill: THEME.muted, 'font-size': 11.5 }, lg).textContent = 'upward (layer violation)';

    // layer bands
    L.rows.forEach((layer, i) => {
      const y = L.rowY(i), c = LAYERS[layer].color, info = data.layers[layer] || { files: 0, loc: 0 };
      el('rect', { x: 14, y: y + 6, width: L.W - 28, height: ROWH - 12, rx: 14, fill: rgba(c, 0.045), stroke: rgba(c, 0.16) }, svg);
      el('rect', { x: 14, y: y + 6, width: 4, height: ROWH - 12, rx: 2, fill: c }, svg);
      el('text', { x: 34, y: y + ROWH / 2 - 4, fill: c, 'font-size': 13.5, 'font-weight': 650 }, svg).textContent = LAYERS[layer].name;
      el('text', { x: 34, y: y + ROWH / 2 + 15, fill: THEME.muted, 'font-size': 11.5 }, svg).textContent = `${info.files} files · ${fmt(info.loc)} lines`;
    });
    if (L.ext.length) {
      el('text', { x: 34, y: L.extY + 19, fill: THEME.muted, 'font-size': 13, 'font-weight': 600 }, svg).textContent = 'External packages';
    }

    // edges
    const { all, pos } = anchors(L);
    const eg = el('g', {}, svg);
    all.forEach(e => {
      const s = e.src, t = e.dst;
      const so = pos[s.id + (e.dir === 'down' ? 'B' : 'T') + ':' + e.key] || 0;
      const to = pos[t.id + (e.dir === 'down' || e.dir === 'same' ? 'T' : 'B') + ':' + e.key] || 0;
      const x1 = s.x + s.w / 2 + so * s.w, x2 = t.x + t.w / 2 + to * t.w;
      let d;
      if (e.dir === 'down') {
        const y1 = s.y + s.h, y2 = t.y - 2, dy = Math.max(26, (y2 - y1) / 2);
        d = `M${x1},${y1} C${x1},${y1 + dy} ${x2},${y2 - dy} ${x2},${y2}`;
      } else if (e.dir === 'up') {
        const y1 = s.y, y2 = t.y + t.h + 2, dy = Math.max(26, (y1 - y2) / 2);
        d = `M${x1},${y1} C${x1},${y1 - dy} ${x2},${y2 + dy} ${x2},${y2}`;
      } else {
        const y = s.y, lift = 30 + Math.min(40, Math.abs(x2 - x1) * 0.12);
        d = `M${x1},${y} C${x1},${y - lift} ${x2},${y - lift} ${x2},${y - 2}`;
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

  function svgString() {
    if (!ctx) return '';
    const clone = ctx.svg.cloneNode(true);
    clone.classList.remove('dim');
    clone.querySelectorAll('.hl,.sel').forEach(n => n.classList.remove('hl', 'sel'));
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(clone);
  }

  function download(name, blob) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  function exportSvg() {
    if (!ctx) return;
    download(ctx.data.project.name + '-architecture.svg', new Blob([svgString()], { type: 'image/svg+xml' }));
  }

  function exportPng() {
    if (!ctx) return;
    const img = new Image();
    const url = URL.createObjectURL(new Blob([svgString()], { type: 'image/svg+xml' }));
    img.onload = () => {
      const scale = 2, c = document.createElement('canvas');
      c.width = ctx.L.W * scale; c.height = ctx.L.H * scale;
      const g = c.getContext('2d');
      g.scale(scale, scale);
      g.drawImage(img, 0, 0);
      URL.revokeObjectURL(url);
      c.toBlob(b => download(ctx.data.project.name + '-architecture.png', b), 'image/png');
    };
    img.src = url;
  }

  return { render, select, exportSvg, exportPng };
})();
