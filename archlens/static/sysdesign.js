// System design view (SVG): runtime units, data stores and external systems in tiers (columns, left to right),
// an ambient request-flow animation, and a step-by-step trace of one request.
const SysView = (() => {
  const NS = 'http://www.w3.org/2000/svg';
  const TIERS = [['actor', 'Users'], ['client', 'Clients'], ['edge', 'Edge / gateway'], ['service', 'Services'],
    ['messaging', 'Messaging'], ['data', 'Data stores'], ['external', 'External services']];
  const TOP = 92, HEAD = 56, VGAP = 28, PAD = 12, COLGAP = 100, NODEH = 60;
  const ICONS = {
    users: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0',
    client: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18',
    mobile: 'M7 2h10a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1zM11 18h2',
    service: 'M4 4h16v6H4zM4 14h16v6H4zM7.5 7h.01M7.5 17h.01',
    worker: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1',
    cli: 'M4 17l6-5-6-5M12 19h8',
    edge: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
    database: 'M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
    cache: 'M13 2 4 14h7l-1 8 9-12h-7z',
    search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-5-5',
    storage: 'M3 7l9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10',
    queue: 'M4 6h16M4 12h16M4 18h10',
    external: 'M7 18h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.5 3.5 0 0 0 7 18z',
    auth: 'M15 7a4 4 0 1 1-3.9 5H3v3h3v3h3v-3h2.1A4 4 0 0 1 15 7z',
    payment: 'M3 6h18v12H3zM3 10h18',
    email: 'M3 6h18v12H3zM3 7l9 6 9-6',
    ai: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z',
    monitoring: 'M4 19h16M7 16V9M12 16V5M17 16v-4',
  };
  let ctx = null; // { svg, data, opts, onSelect, L, flow, trace, raf }

  const textW = (s, px) => String(s || '').length * px;
  const f1 = v => Math.round(v * 10) / 10;
  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  const bez = (p, t) => {
    const u = 1 - t, a = u * u * u, b = 3 * u * u * t, c = 3 * u * t * t, d = t * t * t;
    return [a * p[0][0] + b * p[1][0] + c * p[2][0] + d * p[3][0], a * p[0][1] + b * p[1][1] + c * p[2][1] + d * p[3][1]];
  };
  // a link path is a chain of cubic segments; t in [0,1] runs along all of them
  const along = (segs, t) => {
    if (!segs.cum) {  // share of the path per segment, by chord + control polygon length
      const len = q => (Math.hypot(q[3][0] - q[0][0], q[3][1] - q[0][1]) + [1, 2, 3].reduce((a, i) => a + Math.hypot(q[i][0] - q[i - 1][0], q[i][1] - q[i - 1][1]), 0)) / 2;
      let acc = 0;
      const total = segs.reduce((a, q) => a + len(q), 0) || 1;
      segs.cum = segs.map(q => (acc += len(q) / total));
    }
    let k = segs.cum.findIndex(c => t <= c);
    if (k < 0) k = segs.length - 1;
    const a = k ? segs.cum[k - 1] : 0;
    return bez(segs[k], (t - a) / ((segs.cum[k] - a) || 1));
  };
  const iconFor = n => {
    const fam = sysFamily(n);
    if (n.type === 'unit') return n.kind === 'mobile' ? 'mobile' : n.kind === 'cli' ? 'cli' : fam;
    return ICONS[n.kind] ? n.kind : fam;
  };
  const badgeFor = n => n.type !== 'unit' ? '' : n.routes?.length ? `${n.routes.length} endpoint${n.routes.length > 1 ? 's' : ''}`
    : n.calls ? `${n.calls} call${n.calls > 1 ? 's' : ''}` : '';

  // ---- layout: tiers are columns, left to right ----------------------------------------
  function layout(sys, containerW) {
    const cols = TIERS.filter(([t]) => sys.nodes.some(n => n.tier === t)).map(([tier, label]) => ({ tier, label }));
    const colOf = Object.fromEntries(cols.map((c, i) => [c.tier, i]));
    const nodes = sys.nodes.map(n => {
      const badge = badgeFor(n);
      // the badge sits on the top edge, so only the name and subtitle set the width
      const w = clamp(Math.max(textW(n.name, 7.7), textW(n.sub, 6.3), badge ? textW(badge, 5.9) + 4 : 0) + 56, 130, 250);
      return { ...n, col: colOf[n.tier], w, h: n.type === 'actor' ? 48 : NODEH, badge };
    });
    const byId = Object.fromEntries(nodes.map(n => [n.id, n]));
    const links = sys.links.filter(l => byId[l.s] && byId[l.t]).map(l => ({ ...l }));
    // a link that skips columns gets a thin placeholder in every column it crosses, ordered with the boxes,
    // so it gets its own lane instead of cutting through a box
    const all = { ...byId }, nb = {}, dummies = [];
    const tie = (a, b) => { (nb[a] ||= []).push(b); (nb[b] ||= []).push(a); };
    links.forEach(l => {
      const c0 = byId[l.s].col, c1 = byId[l.t].col, sgn = Math.sign(c1 - c0);
      let prev = l.s;
      l.lane = [];
      for (let c = c0 + sgn; sgn && c !== c1; c += sgn) {
        const d = { id: `~${l.id}:${c}`, dummy: true, col: c, h: 6, name: '', kind: '~' };
        all[d.id] = d; dummies.push(d); l.lane.push(d);
        tie(prev, d.id); prev = d.id;
      }
      tie(prev, l.t);
    });
    const byCol = cols.map((_, i) => [...nodes, ...dummies].filter(n => n.col === i)
      .sort((a, b) => (a.kind || '').localeCompare(b.kind || '') || a.name.localeCompare(b.name)));

    // column widths: every box in a column gets the column's width
    const colW = byCol.map(c => Math.max(130, ...c.filter(n => !n.dummy).map(n => n.w)) + 2 * PAD);
    const gap = COLGAP;
    const colX = [];
    let cx = 14;
    colW.forEach((w, i) => { colX[i] = cx; cx += w + gap; });
    const W = Math.max(cx - gap + 14, 560);
    nodes.forEach(n => { n.w = colW[n.col] - 2 * PAD; n.x = colX[n.col] + PAD; });
    dummies.forEach(d => { d.x = colX[d.col]; d.w = colW[d.col]; });

    // vertical order inside each column
    const Y0 = TOP + HEAD;
    const gapOf = (a, b) => a.dummy && b.dummy ? 6 : a.dummy || b.dummy ? 14 : VGAP;
    const colH = c => c.reduce((s, n, i) => s + n.h + (i ? gapOf(c[i - 1], n) : 0), 0);
    const innerH = Math.max(...byCol.map(colH), 220);
    const pack = c => { let y = Y0 + (innerH - colH(c)) / 2; c.forEach((n, i) => { if (i) y += gapOf(c[i - 1], n); n.y = y; y += n.h; }); };
    byCol.forEach(pack);
    const mid = id => all[id].y + all[id].h / 2;
    for (let it = 0; it < 12; it++) {  // barycenter sweeps: put connected boxes beside each other
      (it % 2 ? [...byCol].reverse() : byCol).forEach(c => {
        c.forEach(n => { const ns = nb[n.id]; n.bc = ns ? ns.reduce((s, id) => s + mid(id), 0) / ns.length : n.y + n.h / 2; });
        c.sort((a, b) => a.bc - b.bc);
        pack(c);
      });
    }
    // then slide each box toward the middle of what it connects to, keeping order and spacing
    const place = c => {
      c.forEach(n => { const ns = nb[n.id]; n.want = (ns ? ns.reduce((a, id) => a + mid(id), 0) / ns.length : n.y + n.h / 2) - n.h / 2; });
      c.forEach((n, i) => { n.y = Math.max(n.want, i ? c[i - 1].y + c[i - 1].h + gapOf(c[i - 1], n) : Y0); });
      for (let i = c.length - 1; i >= 0; i--) {
        const lim = i < c.length - 1 ? c[i + 1].y - gapOf(c[i], c[i + 1]) - c[i].h : Y0 + innerH - c[i].h;
        if (c[i].y > lim) c[i].y = lim;
      }
    };
    for (let it = 0; it < 8; it++) (it % 2 ? [...byCol].reverse() : byCol).forEach(place);
    const placed = [...nodes, ...dummies];
    const minY = Math.min(...placed.map(n => n.y)), maxY = Math.max(...placed.map(n => n.y + n.h));
    const shift = Y0 + (innerH - (maxY - minY)) / 2 - minY;
    placed.forEach(n => { n.y += shift; });
    geometry(links, byId);
    return { cols, colX, colW, nodes, byId, links, W, H: Y0 + innerH + 30 };
  }

  function geometry(links, byId) {
    const slots = {};
    const add = (id, side, key, y) => (slots[id + side] ||= []).push({ key, y });
    const cy = n => n.y + n.h / 2;
    links.forEach((l, i) => {
      const s = byId[l.s], t = byId[l.t];
      l.key = i;
      l.dir = t.col > s.col ? 'right' : t.col < s.col ? 'left' : 'same';
      const first = l.lane[0] || t, last = l.lane[l.lane.length - 1] || s;
      add(s.id, l.dir === 'left' ? 'L' : 'R', i, cy(first));
      add(t.id, l.dir === 'right' ? 'L' : 'R', i, cy(last));
    });
    const pos = {};
    for (const k in slots) {
      slots[k].sort((a, b) => a.y - b.y).forEach((it, j, list) => { pos[k + ':' + it.key] = ((j + 1) / (list.length + 1) - 0.5) * 0.7; });
    }
    const curve = (a, b) => {
      const dx = (b[0] - a[0]) / 2;
      return [a, [a[0] + dx, a[1]], [b[0] - dx, b[1]], b];
    };
    links.forEach(l => {
      const s = byId[l.s], t = byId[l.t];
      const so = pos[s.id + (l.dir === 'left' ? 'L' : 'R') + ':' + l.key] || 0;
      const to = pos[t.id + (l.dir === 'right' ? 'L' : 'R') + ':' + l.key] || 0;
      const y1 = cy(s) + so * s.h, y2 = cy(t) + to * t.h;
      let segs;
      if (l.dir === 'same') {  // loop out to the right of the column
        const x = s.x + s.w, lift = 32 + Math.min(50, Math.abs(y2 - y1) * 0.15);
        segs = [[[x, y1], [x + lift, y1], [x + lift, y2], [t.x + t.w + 3, y2]]];
      } else {
        const right = l.dir === 'right';
        const pts = [[right ? s.x + s.w : s.x, y1]];
        for (const d of l.lane) {  // cross every column in between along its own lane
          const y = d.y + d.h / 2;
          pts.push(right ? [d.x, y] : [d.x + d.w, y], right ? [d.x + d.w, y] : [d.x, y]);
        }
        pts.push([right ? t.x - 3 : t.x + t.w + 3, y2]);
        segs = [];
        for (let i = 0; i < pts.length - 1; i++) {
          const a = pts[i], b = pts[i + 1];
          segs.push(i % 2 ? [a, a, b, b] : curve(a, b));  // odd segments: straight run through a column
        }
      }
      l.segs = segs;
      l.d = 'M' + f1(segs[0][0][0]) + ',' + f1(segs[0][0][1]) + segs.map(q => ' C' + q.slice(1).map(c => f1(c[0]) + ',' + f1(c[1])).join(' ')).join('');
    });
  }

  // first point along the curve where the label box overlaps neither another label nor a box
  function labelSpot(segs, lw, placed, nodes, maxW) {
    const hit = (x, y) => placed.some(r => Math.abs(r.x - x) < (r.w + lw) / 2 + 4 && Math.abs(r.y - y) < 21)
      || nodes.some(n => x + lw / 2 > n.x - 2 && x - lw / 2 < n.x + n.w + 2 && y + 10 > n.y - 2 && y - 10 < n.y + n.h + 2);
    // on the line first, then just above or below it, then beside it
    for (const [dx, dy] of [[0, 0], [0, -1], [0, 1], [0, -2], [0, 2], [1, 0], [-1, 0], [2, 0], [-2, 0]]) {
      for (const t of [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.12, 0.88]) {
        const [bx, by] = along(segs, t);
        const x = Math.min(Math.max(bx + dx * (lw / 2 + 12), lw / 2 + 4), maxW - lw / 2 - 4), y = by + dy * 20;
        if (!hit(x, y)) { placed.push({ x, y, w: lw }); return [x, y]; }
      }
    }
    const [x, y] = along(segs, 0.5);
    placed.push({ x, y, w: lw });
    return [x, y];
  }

  const linkColor = (l, byId) => l.kind === 'visit' || l.kind === 'depends' ? THEME.muted
    : l.kind === 'http' ? sysColor(byId[l.s]) : sysColor(byId[l.t]);

  // ---- drawing ----------------------------------------------------------------------------
  function shape(g, n, color) {
    const w = n.w, h = n.h, fam = sysFamily(n);
    const base = { class: 'bg', stroke: color, fill: THEME.box };
    let dy = 0;
    if (fam === 'database' || fam === 'cache') {
      const ry = 7;
      el('path', { ...base, d: `M0,${ry} A${w / 2},${ry} 0 0 1 ${w},${ry} V${h - ry} A${w / 2},${ry} 0 0 1 0,${h - ry} Z` }, g);
      el('path', { d: `M0,${ry} A${w / 2},${ry} 0 0 0 ${w},${ry}`, fill: 'none', stroke: color, 'stroke-width': 1.2, opacity: 0.75 }, g);
      dy = 5;
    } else if (fam === 'edge') {
      el('path', { ...base, d: `M12,0 H${w - 12} L${w},${h / 2} L${w - 12},${h} H12 L0,${h / 2} Z` }, g);
    } else if (fam === 'storage') {
      el('path', { ...base, d: `M0,4 Q0,0 4,0 H${w - 4} Q${w},0 ${w},4 L${w - 9},${h - 3} Q${w - 10},${h} ${w - 13},${h} H13 Q10,${h} 9,${h - 3} Z` }, g);
    } else if (fam === 'external') {
      el('rect', { ...base, width: w, height: h, rx: h / 2, 'stroke-dasharray': '5 3' }, g);
    } else if (fam === 'users') {
      el('rect', { ...base, width: w, height: h, rx: h / 2 }, g);
    } else if (fam === 'client') {
      el('rect', { ...base, width: w, height: h, rx: 9 }, g);
      el('path', { d: `M0,15 H${w}`, stroke: color, 'stroke-opacity': 0.45 }, g);
      [9, 16, 23].forEach(x => el('circle', { cx: x, cy: 7.5, r: 2, fill: color, opacity: 0.7 }, g));
      dy = 6;
    } else {
      el('rect', { ...base, width: w, height: h, rx: 10, ...(n.implied ? { 'stroke-dasharray': '6 4' } : {}) }, g);
      el('rect', { x: 0, y: 10, width: 3.5, height: h - 20, rx: 1.75, fill: color }, g);
    }
    if (fam === 'queue') {
      [16, 22, 28].forEach(x => el('path', { d: `M${w - x},${16} V${h - 16}`, stroke: color, 'stroke-width': 2.2, 'stroke-linecap': 'round', opacity: 0.55 }, g));
    }
    return dy;
  }

  function render(svg, data, opts, onSelect) {
    stopTrace(true);
    const sys = data.system;
    const wrap = svg.parentElement;
    if (!sys || sys.error || !sys.nodes?.length) {
      svg.innerHTML = '';
      svg.setAttribute('width', 10); svg.setAttribute('height', 10);
      ctx = null;
      return false;
    }
    const L = layout(sys, wrap.clientWidth || 1200);
    const keep = ctx && ctx.data === data ? { selected: ctx.selected, flow: ctx.flow } : { flow: !!opts.flow };
    ctx = { svg, data, opts, onSelect, L, ...keep };
    svg.innerHTML = '';
    sizeSvg(svg, L.W, L.H, opts.fit);
    el('style', {}, svg).textContent = `
      text { font-family: Inter, Segoe UI, system-ui, sans-serif; }
      .lk { fill: none; stroke-opacity: .6; transition: stroke-opacity .15s; }
      .lk.async { stroke-dasharray: 7 5; }
      .lk.unres { stroke-dasharray: 2 4; stroke-opacity: .45; }
      .lk.visit { stroke-opacity: .4; }
      .lbl { pointer-events: none; transition: opacity .15s; }
      .nd { cursor: pointer; transition: opacity .15s; }
      .nd .bg { stroke-width: 1.4; }
      .nd:hover .bg, .nd.sel .bg { fill: ${THEME.boxHover}; stroke-width: 2.4; }
      .hit { fill: none; stroke: transparent; stroke-width: 12; cursor: pointer; }
      svg.dim .lk, svg.tracing .lk { stroke-opacity: .07; }
      svg.dim .lbl, svg.tracing .lbl { opacity: .15; }
      svg.dim .nd, svg.tracing .nd { opacity: .25; }
      svg.dim .lk.hl, svg.tracing .lk.hl { stroke-opacity: 1; }
      svg.dim .lbl.hl, svg.tracing .lbl.hl { opacity: 1; }
      svg.dim .nd.hl, svg.tracing .nd.hl { opacity: 1; }
      svg.tracing .nd.seen { opacity: .7; }
      svg.tracing .lk.seen { stroke-opacity: .45; }`;
    const defs = el('defs', {}, svg);
    const marker = color => {
      const id = 'sm' + color.replace('#', '');
      if (!defs.querySelector('#' + id)) {
        const m = el('marker', { id, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 9, markerHeight: 9, orient: 'auto-start-reverse', markerUnits: 'userSpaceOnUse' }, defs);
        el('path', { d: 'M0,1 L10,5 L0,9 z', fill: color }, m);
      }
      return `url(#${id})`;
    };
    const glow = el('filter', { id: 'sglow', x: '-50%', y: '-50%', width: '200%', height: '200%' }, defs);
    el('feGaussianBlur', { stdDeviation: 3 }, glow);
    el('rect', { x: 0, y: 0, width: L.W, height: L.H, fill: THEME.bg }, svg);

    // header and legend
    const p = data.project, sm = sys.summary;
    const stores = sys.nodes.filter(n => n.tier === 'data' || n.tier === 'messaging').length;
    const ext = sys.nodes.filter(n => n.tier === 'external').length;
    el('text', { x: 24, y: 34, fill: THEME.text, 'font-size': 19, 'font-weight': 700 }, svg).textContent = p.name + ' · system design';
    el('text', { x: 24, y: 56, fill: THEME.muted, 'font-size': 12.5 }, svg).textContent =
      `${sm.units} running part${sm.units !== 1 ? 's' : ''} · ${stores} data store${stores !== 1 ? 's' : ''} · ${ext} external service${ext !== 1 ? 's' : ''} · ${sm.endpoints} endpoints` +
      (sm.totalCalls ? ` · ${sm.matchedCalls}/${sm.totalCalls} client calls matched to routes` : '');
    const lg = el('g', { transform: 'translate(24, 68)' }, svg);  // under the subtitle: wide drawings scroll sideways
    [['M0,6 L30,6', '', 'call'], ['M96,6 L126,6', '7 5', 'async / queue'], ['M222,6 L252,6', '2 4', 'inferred']].forEach(([d, dash, label], i) => {
      el('path', { d, stroke: THEME.muted, 'stroke-width': 2, fill: 'none', 'stroke-dasharray': dash, 'marker-end': marker(THEME.muted) }, lg);
      el('text', { x: [38, 134, 260][i], y: 10, fill: THEME.muted, 'font-size': 11.5 }, lg).textContent = label;
    });

    // tier columns
    L.cols.forEach((c, i) => {
      const x = L.colX[i], w = L.colW[i];
      const count = L.nodes.filter(n => n.col === i).length;
      el('rect', { x, y: TOP, width: w, height: L.H - TOP - 14, rx: 14, fill: rgba(THEME.muted, THEME.bandAlpha * 0.7), stroke: THEME.muted, 'stroke-opacity': 0.12 }, svg);
      el('text', { x: x + PAD, y: TOP + 24, fill: THEME.text, 'font-size': 13, 'font-weight': 650 }, svg).textContent = c.label;
      el('text', { x: x + PAD, y: TOP + 42, fill: THEME.muted, 'font-size': 11.5 }, svg).textContent = `${count} box${count > 1 ? 'es' : ''}`;
    });

    // links, then their labels, then the hit areas (so labels stay readable)
    const lg2 = el('g', {}, svg), labels = el('g', {}, svg), hits = el('g', {}, svg);
    const placed = [];
    L.links.forEach(l => {
      const color = linkColor(l, L.byId);
      l.color = color;
      const w = l.kind === 'visit' ? 1.4 : 1.4 + Math.min(3, Math.log2(1 + l.n) * 0.8);
      const cls = 'lk' + (l.async ? ' async' : '') + (l.unresolved ? ' unres' : '') + (l.kind === 'visit' ? ' visit' : '');
      l.elem = el('path', { d: l.d, stroke: color, 'stroke-width': f1(w), 'marker-end': marker(color), class: cls, 'data-s': l.s, 'data-t': l.t, 'data-l': l.id }, lg2);
      if (opts.labels !== false && l.label && l.kind !== 'visit') {
        const lw = textW(l.label, 6.1) + 12;
        const [mx, my] = labelSpot(l.segs, lw, placed, L.nodes, L.W);
        const g = el('g', { class: 'lbl', transform: `translate(${f1(mx - lw / 2)},${f1(my - 9)})`, 'data-l': l.id }, labels);
        el('rect', { width: lw, height: 18, rx: 9, fill: THEME.bg, stroke: color, 'stroke-opacity': 0.35 }, g);
        el('text', { x: lw / 2, y: 12.5, fill: THEME.text, 'font-size': 10.5, 'text-anchor': 'middle', opacity: 0.85 }, g).textContent = l.label;
        l.lbl = g;
      }
      const hit = el('path', { d: l.d, class: 'hit' }, hits);
      el('title', {}, hit).textContent = `${L.byId[l.s].name} → ${L.byId[l.t].name}: ${l.label}${l.unresolved ? ' (inferred)' : ''}`;
      hit.addEventListener('mouseenter', () => focusLink(l.id));
      hit.addEventListener('mouseleave', () => focus(null));
      hit.addEventListener('click', ev => { ev.stopPropagation(); onSelect({ type: 'syslink', id: l.id }); });
    });

    // boxes
    const ng = el('g', {}, svg);
    L.nodes.forEach(n => {
      const color = sysColor(n);
      const g = el('g', { class: 'nd', transform: `translate(${f1(n.x)},${f1(n.y)})`, 'data-id': n.id }, ng);
      const dy = shape(g, n, color);
      const ic = el('g', { transform: `translate(14,${f1(n.h / 2 - 9 + dy / 2)}) scale(0.75)` }, g);
      el('path', { d: ICONS[iconFor(n)] || ICONS.service, fill: 'none', stroke: color, 'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }, ic);
      const tx = 40;
      el('text', { x: tx, y: n.h / 2 - 2 + dy, fill: THEME.text, 'font-size': 13, 'font-weight': 600 }, g).textContent = n.name;
      if (n.sub) el('text', { x: tx, y: n.h / 2 + 14 + dy, fill: THEME.muted, 'font-size': 11 }, g).textContent = n.sub;
      if (n.badge) {
        const bw = textW(n.badge, 5.9) + 12;
        el('rect', { x: n.w - bw - 10, y: -8, width: bw, height: 16, rx: 8, fill: THEME.bg, stroke: rgba(color, 0.6) }, g);
        el('rect', { x: n.w - bw - 10, y: -8, width: bw, height: 16, rx: 8, fill: rgba(color, 0.14) }, g);
        el('text', { x: n.w - bw / 2 - 10, y: 3.5, fill: color, 'font-size': 10.5, 'font-weight': 600, 'text-anchor': 'middle' }, g).textContent = n.badge;
      }
      el('title', {}, g).textContent = [n.kindName || n.sub, ...(n.evidence || []).slice(0, 3).map(e => '· ' + e.text)].filter(Boolean).join('\n') + (n.implied ? '\n(implied: no separate process is declared)' : '');
      g.addEventListener('mouseenter', () => { if (!ctx.trace) focus(n.id); });
      g.addEventListener('mouseleave', () => { if (!ctx.trace) focus(null); });
      g.addEventListener('click', ev => { ev.stopPropagation(); onSelect({ type: 'sys', id: n.id }); });
      n.elem = g;
    });
    ctx.particles = el('g', { class: 'particles', 'pointer-events': 'none' }, svg);
    svg.onclick = () => onSelect(null);
    if (ctx.selected) select(ctx.selected);
    if (ctx.flow) startFlow(); else stopFlow();
    return true;
  }

  // ---- hover / selection --------------------------------------------------------------
  function clearHl() {
    ctx.svg.querySelectorAll('.hl').forEach(n => n.classList.remove('hl'));
  }
  function focus(id) {
    if (!ctx || ctx.trace) return;
    clearHl();
    if (!id) { ctx.svg.classList.remove('dim'); return; }
    ctx.svg.classList.add('dim');
    ctx.L.byId[id]?.elem?.classList.add('hl');
    ctx.L.links.forEach(l => {
      if (l.s === id || l.t === id) {
        l.elem.classList.add('hl'); l.lbl?.classList.add('hl');
        ctx.L.byId[l.s === id ? l.t : l.s].elem.classList.add('hl');
      }
    });
  }
  function focusLink(lid) {
    if (!ctx || ctx.trace) return;
    clearHl();
    const l = ctx.L.links.find(x => x.id === lid);
    if (!l) return;
    ctx.svg.classList.add('dim');
    [l.elem, l.lbl, ctx.L.byId[l.s].elem, ctx.L.byId[l.t].elem].forEach(e => e?.classList.add('hl'));
  }
  function select(sel) {
    if (!ctx) return;
    ctx.selected = sel;
    ctx.svg.querySelectorAll('.nd.sel').forEach(n => n.classList.remove('sel'));
    if (sel?.type === 'sys') ctx.L.byId[sel.id]?.elem?.classList.add('sel');
  }

  // ---- ambient flow -------------------------------------------------------------------
  function startFlow() {
    if (!ctx) return;
    ctx.flow = true;
    ctx.particles.innerHTML = '';
    ctx.dots = [];
    ctx.L.links.forEach(l => {
      if (l.kind === 'depends') return;
      const k = l.kind === 'visit' ? 1 : 1 + Math.min(3, Math.floor(Math.log2(1 + l.n)));
      for (let j = 0; j < k; j++) {
        const c = el('circle', { r: l.async ? 3.2 : 2.6, fill: l.color, opacity: l.unresolved ? 0.5 : 0.95 }, ctx.particles);
        ctx.dots.push({ l, c, off: j / k + (l.key % 7) * 0.037, dur: l.async ? 3.4 : l.kind === 'visit' ? 2.6 : 1.9 });
      }
    });
    loop();
  }
  function stopFlow() {
    if (!ctx) return;
    ctx.flow = false;
    ctx.dots = [];
    if (!ctx.trace) ctx.particles.innerHTML = '';
  }
  function loop() {
    cancelAnimationFrame(ctx.raf);
    let last = performance.now();
    const frame = now => {
      if (!ctx) return;
      const dt = Math.min(0.25, (now - last) / 1000);  // real time, unless frames stall (hidden tab)
      last = now;
      if (ctx.flow) {
        const t = now / 1000;
        ctx.dots.forEach(d => {
          const ph = (t / d.dur + d.off) % 1;
          const [x, y] = along(d.l.segs, ph);
          d.c.setAttribute('cx', f1(x)); d.c.setAttribute('cy', f1(y));
          d.c.setAttribute('opacity', (Math.sin(ph * Math.PI) * (d.l.unresolved ? 0.5 : 0.95)).toFixed(2));
        });
      }
      if (ctx.trace) stepTrace(dt);
      if (ctx.flow || ctx.trace) ctx.raf = requestAnimationFrame(frame);
    };
    ctx.raf = requestAnimationFrame(frame);
  }
  function pause() { if (ctx) cancelAnimationFrame(ctx.raf); }
  function resume() { if (ctx && (ctx.flow || ctx.trace)) loop(); }

  // ---- request trace --------------------------------------------------------------------
  function findLink(a, b) {
    const L = ctx.L.links;
    const f = L.find(l => l.s === a && l.t === b && l.kind !== 'depends');
    if (f) return { link: f, reverse: false };
    const r = L.find(l => l.s === b && l.t === a && l.kind !== 'depends');
    return r ? { link: r, reverse: true } : null;
  }
  const VERB = { database: 'queries', cache: 'checks', search: 'searches', storage: 'reads or writes files in', payment: 'calls',
    email: 'sends mail through', ai: 'calls', auth: 'verifies with', external: 'calls', monitoring: 'reports to' };

  function buildSteps(ep) {
    const B = ctx.L.byId, steps = [];
    const unit = B[ep.unit];
    if (!unit) return steps;
    const name = id => B[id]?.name || id;
    const go = (a, b, text, phase) => {
      const f = findLink(a, b);
      if (f) steps.push({ ...f, a, b, text, phase });
      return !!f;
    };
    const caller = ep.callers.length ? B[ep.callers[0].unit] : null;
    const entry = caller || unit;
    const open = ctx.L.links.find(l => l.s === 'users' && l.t === entry.id)
      || ctx.L.links.find(l => l.s === 'users' && ctx.L.links.some(x => x.s === l.t && x.t === entry.id && x.kind === 'edge'));
    if (open) {
      if (open.t === entry.id) go('users', entry.id, `A user opens ${entry.name}`, 'req');
      else { go('users', open.t, `A user opens ${name(open.t)}`, 'req'); go(open.t, entry.id, `${name(open.t)} hands over to ${entry.name}`, 'req'); }
    }
    const back = [];
    if (caller && caller.id !== unit.id) {
      const via = ctx.L.links.find(l => l.s === caller.id && l.kind === 'http' && (l.via || []).includes(unit.id));
      if (via) {
        go(caller.id, via.t, `${caller.name} sends ${ep.method} ${ep.path} to ${name(via.t)}`, 'req');
        go(via.t, unit.id, `${name(via.t)} forwards it to ${unit.name}`, 'req');
        back.push([via.t, unit.id], [caller.id, via.t]);
      } else if (go(caller.id, unit.id, `${caller.name} sends ${ep.method} ${ep.path} to ${unit.name}`, 'req')) {
        back.push([caller.id, unit.id]);
      }
    } else if (!steps.length) {
      steps.push({ link: null, a: unit.id, b: unit.id, text: `${unit.name} receives ${ep.method} ${ep.path}`, phase: 'req' });
    }
    const later = [];
    ep.touches.forEach(rid => {
      const r = B[rid];
      if (!r) return;
      if (r.kind === 'queue') {
        go(unit.id, rid, `${unit.name} puts a job on ${r.name}`, 'req');
        const w = ctx.L.links.find(l => l.t === rid && B[l.s]?.kind === 'worker');
        if (w) later.push([rid, w.s, `${name(w.s)} picks the job up after the response is sent`]);
      } else {
        go(unit.id, rid, `${unit.name} ${VERB[r.kind] || 'uses'} ${r.name}`, 'req');
        go(rid, unit.id, `${r.name} answers ${unit.name}`, 'res');
      }
    });
    back.forEach(([a, b]) => go(b, a, `The response travels back to ${name(a)}`, 'res'));
    later.forEach(([a, b, text]) => go(a, b, text, 'async'));
    return steps;
  }

  function startTrace(ep, onEnd) {
    if (!ctx) return false;
    stopTrace(true);
    const steps = buildSteps(ep);
    if (!steps.length) return false;
    const colorOf = ph => ph === 'res' ? THEME.text : ph === 'async' ? SYS.queue : `rgb(${THEME.accentRgb})`;
    const halo = el('circle', { r: 11, filter: 'url(#sglow)', opacity: 0.7 }, ctx.particles);
    const dot = el('circle', { r: 5.5 }, ctx.particles);
    ctx.trace = { steps, i: 0, t: 0, hold: 0, halo, dot, colorOf, onEnd, ep };
    ctx.svg.classList.add('tracing');
    ctx.svg.classList.remove('dim');
    highlightStep();
    loop();
    return true;
  }
  function highlightStep() {
    const tr = ctx.trace, st = tr.steps[tr.i];
    clearHl();
    [st.a, st.b].forEach(id => { const e = ctx.L.byId[id]?.elem; if (e) e.classList.add('hl', 'seen'); });
    if (st.link) { st.link.elem.classList.add('hl', 'seen'); st.link.lbl?.classList.add('hl'); }
    const c = tr.colorOf(st.phase);
    tr.dot.setAttribute('fill', c); tr.halo.setAttribute('fill', c);
    caption(`Step ${tr.i + 1} of ${tr.steps.length} · ${st.text}`);
  }
  function stepTrace(dt) {
    const tr = ctx.trace;
    if (tr.hold > 0) { tr.hold -= dt; return; }
    const st = tr.steps[tr.i];
    tr.t += dt / (st.link ? 1.05 : 0.8);
    const t = Math.min(1, tr.t);
    if (st.link) {
      const ease = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      const [x, y] = along(st.link.segs, st.reverse ? 1 - ease : ease);
      [tr.dot, tr.halo].forEach(c => { c.setAttribute('cx', f1(x)); c.setAttribute('cy', f1(y)); });
    }
    if (tr.t >= 1) {
      tr.i++; tr.t = 0; tr.hold = 0.28;
      if (tr.i >= tr.steps.length) {
        const n = tr.steps.length, ep = tr.ep, end = tr.onEnd;
        stopTrace(false);
        caption(`${ep.method} ${ep.path}: ${n} steps. Pick another request or press Trace to replay.`);
        end?.();
        return;
      }
      highlightStep();
    }
  }
  function stopTrace(clearCaption) {
    if (!ctx || !ctx.trace) { if (clearCaption) caption(''); return; }
    ctx.trace.dot.remove(); ctx.trace.halo.remove();
    ctx.trace = null;
    ctx.svg.classList.remove('tracing');
    ctx.svg.querySelectorAll('.seen').forEach(n => n.classList.remove('seen'));
    clearHl();
    if (clearCaption) caption('');
  }
  let captionEl = null;
  function caption(text) { if (captionEl) captionEl.textContent = text; }
  function setCaption(elm) { captionEl = elm; }

  // ---- export -----------------------------------------------------------------------------
  function exportSvg() {
    if (!ctx) return;
    downloadBlob(ctx.data.project.name + '-system-design.svg', new Blob([svgMarkup(ctx.svg, '.particles, .hit')], { type: 'image/svg+xml' }));
  }
  function exportPng() {
    if (ctx) downloadSvgAsPng(svgMarkup(ctx.svg, '.particles, .hit'), ctx.L.W, ctx.L.H, ctx.data.project.name + '-system-design.png');
  }

  return {
    render, select, focus, startFlow, stopFlow, pause, resume, startTrace, stopTrace: () => stopTrace(true), setCaption,
    exportSvg, exportPng,
    get flowing() { return !!ctx?.flow; }, get tracing() { return !!ctx?.trace; },
  };
})();
