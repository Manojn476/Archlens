// Animated architecture view (canvas).
// 1. Build: layers assemble top to bottom, files pop in, import edges draw themselves.
// 2. Flow: particles travel along every dependency, caller -> callee.
// 3. Trace: from an entry point, follow dependencies hop by hop (breadth-first).
class AnimView {
  constructor(canvas, wrap, caption, tooltip, onSelect) {
    this.c = canvas; this.g = canvas.getContext('2d');
    this.wrap = wrap; this.caption = caption; this.tooltip = tooltip; this.onSelect = onSelect;
    this.view = { x: 0, y: 0, k: 1 };
    this.speed = 1; this.playing = true; this.running = false;
    this.t = 0; this.nodes = []; this.edges = [];
    this.hover = null; this.sel = null; this.trace = null;
    this.ROWH = 150; this.RD = 1.0; // seconds between layers during build
    new ResizeObserver(() => this.resize()).observe(wrap);
    this.bindEvents();
  }

  setData(data, opts) {
    this.data = data;
    const nodes = data.nodes.filter(n => opts.tests || n.layer !== 'test').map(n => ({ ...n }));
    const byId = new Map(nodes.map(n => [n.id, n]));
    this.byId = byId;
    this.nodes = nodes;
    this.edges = data.edges.filter(e => byId.has(e.s) && byId.has(e.t)).map(e => ({ s: byId.get(e.s), t: byId.get(e.t), v: e.v }));
    this.out = new Map(nodes.map(n => [n.id, []]));
    this.inn = new Map(nodes.map(n => [n.id, []]));
    this.edges.forEach(e => { this.out.get(e.s.id).push(e); this.inn.get(e.t.id).push(e); });
    this.layout();
    this.t = 0; this.trace = null; this.sel = null; this.hover = null;
    this.fit();
  }

  layout() {
    const rnd = mulberry32(7);
    const nodes = this.nodes, ROWH = this.ROWH;
    this.rows = ORDER.filter(l => nodes.some(n => n.layer === l));
    const W = this.W = clamp(Math.sqrt(nodes.length) * 120, 1000, 3400);
    this.H = this.rows.length * ROWH;
    // components ordered by where their files sit, so related files stay in the same column
    const comps = [...new Set(nodes.map(n => n.comp))];
    const meanRow = c => { const f = nodes.filter(n => n.comp === c); return f.reduce((s, n) => s + this.rows.indexOf(n.layer), 0) / f.length; };
    comps.sort((a, b) => a.localeCompare(b) || meanRow(a) - meanRow(b));
    const anchor = new Map(comps.map((c, i) => [c, (i + 0.5) / comps.length * W]));
    nodes.forEach(n => {
      n.row = this.rows.indexOf(n.layer);
      n.cy = n.row * ROWH + ROWH / 2;
      n.ax = anchor.get(n.comp);
      n.x = n.ax + (rnd() - 0.5) * 120;
      n.y = n.cy + (rnd() - 0.5) * ROWH * 0.5;
      n.r = 4.5 + Math.min(9, Math.sqrt(n.loc) / 3) + Math.min(4, n.fanIn * 0.6);
      n.color = LAYERS[n.layer].color;
    });
    // force simulation: repulsion + springs along imports + pull to component column, y held inside its layer band
    const N = nodes.length;
    const iters = clamp(Math.floor(5e7 / Math.max(1, N * N)), 40, 320);
    const band = ROWH * 0.33;
    nodes.forEach((n, i) => { n.i = i; });
    for (let it = 0; it < iters; it++) {
      const a = 1 - it / iters;
      const fx = new Float64Array(N), fy = new Float64Array(N);
      for (let i = 0; i < N; i++) {
        const p = nodes[i];
        for (let j = i + 1; j < N; j++) {
          const q = nodes[j];
          let dx = p.x - q.x, dy = (p.y - q.y) * 1.6;
          const d2 = dx * dx + dy * dy + 0.01;
          if (d2 > 260 * 260) continue;
          const d = Math.sqrt(d2), f = Math.min(30, 6000 / d2);
          dx /= d; dy /= d;
          fx[i] += dx * f; fy[i] += dy * f; fx[j] -= dx * f; fy[j] -= dy * f;
        }
      }
      this.edges.forEach(e => {
        const dx = e.t.x - e.s.x, f = dx * 0.005;
        fx[e.s.i] += f; fx[e.t.i] -= f;
      });
      nodes.forEach((n, i) => {
        fx[i] += (n.ax - n.x) * 0.012;
        fy[i] += (n.cy - n.y) * 0.04;
        n.x = clamp(n.x + clamp(fx[i], -24, 24) * a, 20, W - 20);
        n.y = clamp(n.y + clamp(fy[i], -24, 24) * a, n.cy - band, n.cy + band);
      });
    }
    nodes.forEach(n => { n.appear = n.row * this.RD + (n.x / W) * 0.55; });
    this.buildEnd = this.rows.length * this.RD + 1.0;
    const rnd2 = mulberry32(11);
    const maxParticles = 700;
    this.edges.forEach(e => {
      const mx = (e.s.x + e.t.x) / 2, my = (e.s.y + e.t.y) / 2;
      const dx = e.t.x - e.s.x, dy = e.t.y - e.s.y;
      if (e.s.row === e.t.row) { e.cx = mx; e.cy = my - Math.max(30, Math.abs(dx) * 0.25); }
      else { e.cx = mx - dy * 0.12; e.cy = my + dx * 0.12; } // slight sideways bend
      e.appear = Math.max(e.s.appear, e.t.appear) + 0.25;
      e.off = rnd2(); e.spd = 0.22 + rnd2() * 0.18;
      e.particle = this.edges.length <= maxParticles || rnd2() < maxParticles / this.edges.length;
    });
  }

  // ---- view ------------------------------------------------------------
  resize() {
    const r = this.wrap.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const dpr = window.devicePixelRatio || 1;
    this.cw = r.width; this.ch = r.height; this.dpr = dpr;
    this.c.width = Math.round(r.width * dpr); this.c.height = Math.round(r.height * dpr);
    // keep the picture centred when the panel opens or closes, unless the user moved the view
    if ((!this.fitted || !this.userMoved) && this.nodes.length) this.fit();
  }

  fit() {
    if (!this.cw) { this.fitted = false; return; }
    const padL = 150; // room for the layer labels left of x=0
    const k = Math.min(this.cw / (this.W + padL + 40), this.ch / (this.H + 70), 1.6);
    this.view = { k, x: (this.cw - (this.W + padL) * k) / 2 + padL * k, y: (this.ch - this.H * k) / 2 - 10 };
    this.fitted = true;
    this.userMoved = false;
  }

  toWorld(px, py) { return [(px - this.view.x) / this.view.k, (py - this.view.y) / this.view.k]; }

  pick(px, py) {
    const [x, y] = this.toWorld(px, py);
    let best = null, bd = Infinity;
    for (const n of this.nodes) {
      if (this.t < n.appear) continue;
      const d = Math.hypot(n.x - x, n.y - y);
      if (d < n.r + 6 / this.view.k && d < bd) { best = n; bd = d; }
    }
    return best;
  }

  bindEvents() {
    let drag = null;
    this.c.addEventListener('pointerdown', ev => {
      drag = { x: ev.clientX, y: ev.clientY, vx: this.view.x, vy: this.view.y, moved: false };
      this.c.setPointerCapture(ev.pointerId);
    });
    this.c.addEventListener('pointermove', ev => {
      const r = this.c.getBoundingClientRect();
      const px = ev.clientX - r.left, py = ev.clientY - r.top;
      if (drag) {
        const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
        if (Math.abs(dx) + Math.abs(dy) > 3) { drag.moved = true; this.userMoved = true; this.wrap.classList.add('grabbing'); }
        this.view.x = drag.vx + dx; this.view.y = drag.vy + dy;
        this.tooltip.hidden = true;
        return;
      }
      const n = this.pick(px, py);
      this.hover = n;
      this.c.style.cursor = n ? 'pointer' : '';
      if (n) {
        this.tooltip.hidden = false;
        this.tooltip.innerHTML = `<b>${esc(n.name)}</b> <span style="color:${n.color}">· ${LAYERS[n.layer].name}</span>
          <div class="p">${esc(n.id)}</div>
          <div class="muted">${n.loc} lines · ${pct(n.conf)} confidence · ${n.fanIn} in / ${n.fanOut} out</div>`;
        const tx = Math.min(px + 14, this.cw - 370), ty = py + 16 > this.ch - 90 ? py - 80 : py + 16;
        this.tooltip.style.left = tx + 'px'; this.tooltip.style.top = ty + 'px';
      } else this.tooltip.hidden = true;
    });
    this.c.addEventListener('pointerup', ev => {
      this.wrap.classList.remove('grabbing');
      if (drag && !drag.moved) {
        const r = this.c.getBoundingClientRect();
        const n = this.pick(ev.clientX - r.left, ev.clientY - r.top);
        this.onSelect(n ? { type: 'file', id: n.id } : null);
      }
      drag = null;
    });
    this.c.addEventListener('pointerleave', () => { this.hover = null; this.tooltip.hidden = true; });
    this.c.addEventListener('wheel', ev => {
      ev.preventDefault();
      const r = this.c.getBoundingClientRect();
      const px = ev.clientX - r.left, py = ev.clientY - r.top;
      const k2 = clamp(this.view.k * Math.exp(-ev.deltaY * 0.0015), 0.15, 5);
      this.userMoved = true;
      this.view.x = px - (px - this.view.x) * (k2 / this.view.k);
      this.view.y = py - (py - this.view.y) * (k2 / this.view.k);
      this.view.k = k2;
    }, { passive: false });
  }

  // ---- control ---------------------------------------------------------
  start() {
    if (this.running) return;
    this.running = true;
    this.resize();
    let last = performance.now();
    const loop = now => {
      if (!this.running) return;
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (this.playing) this.t += dt * this.speed;
      this.draw();
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }
  stop() { this.running = false; }
  replay() { this.t = 0; this.trace = null; this.playing = true; }
  select(id) { this.sel = id ? this.byId?.get(id) || null : null; }
  recolor() { this.nodes.forEach(n => { n.color = LAYERS[n.layer].color; }); }

  // PNG of the current frame, on the theme background
  snapshot(name) {
    if (!this.cw) return;
    this.draw();
    const out = document.createElement('canvas');
    out.width = this.c.width; out.height = this.c.height;
    const g = out.getContext('2d');
    g.fillStyle = THEME.bg;
    g.fillRect(0, 0, out.width, out.height);
    g.drawImage(this.c, 0, 0);
    out.toBlob(b => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(b);
      a.download = name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    }, 'image/png');
  }

  startTrace(id) {
    let start = id && this.byId.get(id);
    if (!start) {
      // the entry point that reaches the most files
      let best = -1;
      for (const n of this.nodes) {
        if (this.inn.get(n.id).length || !this.out.get(n.id).length || n.layer === 'test') continue;
        const reach = this.bfs(n).order.length;
        if (reach > best) { best = reach; start = n; }
      }
      start ||= this.nodes[0];
    }
    if (!start) return null;
    const res = this.bfs(start);
    this.trace = { start, t0: Math.max(this.t, this.buildEnd), hop: 1.0, ...res };
    this.t = this.trace.t0;
    this.playing = true;
    return start;
  }
  stopTrace() { this.trace = null; }

  bfs(start) {
    const level = new Map([[start.id, 0]]), order = [start], treeEdges = [];
    for (let i = 0; i < order.length; i++) {
      const n = order[i];
      for (const e of this.out.get(n.id)) {
        if (!level.has(e.t.id)) {
          level.set(e.t.id, level.get(n.id) + 1);
          order.push(e.t);
          treeEdges.push(e);
        }
      }
    }
    const depth = Math.max(0, ...level.values());
    return { level, order, treeEdges, depth };
  }

  // ---- drawing ---------------------------------------------------------
  qpt(e, u) {
    const a = 1 - u;
    return [a * a * e.s.x + 2 * a * u * e.cx + u * u * e.t.x, a * a * e.s.y + 2 * a * u * e.cy + u * u * e.t.y];
  }

  draw() {
    const g = this.g, t = this.t, v = this.view;
    if (!this.cw) return;
    g.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    g.clearRect(0, 0, this.cw, this.ch);
    if (!this.nodes.length) return;
    g.translate(v.x, v.y);
    g.scale(v.k, v.k);
    const tr = this.trace, tt = tr ? t - tr.t0 : 0, curHop = tr ? Math.floor(tt / tr.hop) : 0;
    const focus = !tr && this.sel ? this.sel : (!tr && this.hover ? this.hover : null);
    const near = focus ? new Set([focus.id, ...this.out.get(focus.id).map(e => e.t.id), ...this.inn.get(focus.id).map(e => e.s.id)]) : null;
    const lit = n => tr ? (tr.level.has(n.id) && tr.level.get(n.id) <= curHop) : (!near || near.has(n.id));

    // layer bands
    this.rows.forEach((layer, i) => {
      const a = clamp((t - i * this.RD) / 0.5, 0, 1);
      if (a <= 0) return;
      const c = LAYERS[layer].color, y = i * this.ROWH;
      g.fillStyle = rgba(c, THEME.bandAlpha * a);
      g.strokeStyle = rgba(c, 0.18 * a);
      g.lineWidth = 1 / v.k;
      roundRect(g, -140, y + 8, this.W + 160, this.ROWH - 16, 16);
      g.fill(); g.stroke();
      g.fillStyle = rgba(c, a);
      g.fillRect(-140, y + 8, 4, this.ROWH - 16);
      g.font = '600 15px Inter, Segoe UI, sans-serif';
      g.fillText(LAYERS[layer].name, -124, y + this.ROWH / 2 - 2);
      g.fillStyle = rgba(THEME.muted, a);
      g.font = '12px Inter, Segoe UI, sans-serif';
      const cnt = this.nodes.filter(n => n.layer === layer).length;
      g.fillText(`${cnt} file${cnt > 1 ? 's' : ''}`, -124, y + this.ROWH / 2 + 16);
    });

    // edges
    for (const e of this.edges) {
      const p = clamp((t - e.appear) / 0.6, 0, 1);
      if (p <= 0) continue;
      let alpha = 0.22;
      if (tr) {
        const ls = tr.level.get(e.s.id), lt = tr.level.get(e.t.id);
        alpha = ls !== undefined && lt !== undefined && lt === ls + 1 && lt <= curHop ? 0.6 : 0.04;
      } else if (near) alpha = (e.s === focus || e.t === focus) ? 0.75 : 0.05;
      const color = e.v ? THEME.violation : e.s.color;
      g.strokeStyle = rgba(color, alpha);
      g.lineWidth = (e.v ? 1.6 : 1.1) / Math.sqrt(v.k);
      g.setLineDash(e.v ? [5, 4] : []);
      g.beginPath();
      g.moveTo(e.s.x, e.s.y);
      if (p < 1) { // partial curve: de Casteljau split at p
        const c1x = e.s.x + (e.cx - e.s.x) * p, c1y = e.s.y + (e.cy - e.s.y) * p;
        const [ex, ey] = this.qpt(e, p);
        g.quadraticCurveTo(c1x, c1y, ex, ey);
      } else g.quadraticCurveTo(e.cx, e.cy, e.t.x, e.t.y);
      g.stroke();
    }
    g.setLineDash([]);

    // particles
    if (tr) {
      for (const e of tr.treeEdges) {
        const k = tr.level.get(e.s.id);
        if (k !== curHop) continue;
        const u = clamp((tt - k * tr.hop) / tr.hop, 0, 1);
        const [px, py] = this.qpt(e, u);
        glow(g, px, py, 5, e.s.color, 1);
      }
    } else {
      for (const e of this.edges) {
        if (!e.particle || t < e.appear + 0.6) continue;
        if (near && !(e.s === focus || e.t === focus)) continue;
        const u = (t * e.spd + e.off) % 1;
        const color = e.v ? THEME.violation : e.s.color;
        for (let k = 3; k >= 0; k--) {
          const uu = u - k * 0.018;
          if (uu < 0) continue;
          const [px, py] = this.qpt(e, uu);
          g.fillStyle = rgba(color, k ? 0.25 / k : 0.95);
          g.beginPath(); g.arc(px, py, k ? 1.6 : 2.4, 0, Math.PI * 2); g.fill();
        }
      }
    }

    // nodes
    const showLabels = v.k > 0.75 || this.nodes.length < 60;
    for (const n of this.nodes) {
      const age = t - n.appear;
      if (age <= 0) continue;
      const s = easeOutBack(clamp(age / 0.45, 0, 1));
      const on = lit(n);
      const r = n.r * s;
      if (age < 0.9) { // landing ripple
        const q = age / 0.9;
        g.strokeStyle = rgba(n.color, 0.5 * (1 - q));
        g.lineWidth = 1.5 / v.k;
        g.beginPath(); g.arc(n.x, n.y, n.r + q * 18, 0, Math.PI * 2); g.stroke();
      }
      if (tr && on && tr.level.get(n.id) === curHop) {
        const q = (tt % tr.hop) / tr.hop;
        g.strokeStyle = rgba(n.color, 0.8 * (1 - q));
        g.lineWidth = 2 / v.k;
        g.beginPath(); g.arc(n.x, n.y, n.r + 4 + q * 16, 0, Math.PI * 2); g.stroke();
      }
      g.globalAlpha = on ? 1 : 0.16;
      g.fillStyle = THEME.nodeBase;
      g.beginPath(); g.arc(n.x, n.y, r + 1.5, 0, Math.PI * 2); g.fill();
      g.fillStyle = rgba(n.color, 0.9);
      g.beginPath(); g.arc(n.x, n.y, r, 0, Math.PI * 2); g.fill();
      if (n === this.sel || n === this.hover || (tr && n === tr.start)) {
        g.strokeStyle = THEME.text;
        g.lineWidth = 2 / v.k;
        g.beginPath(); g.arc(n.x, n.y, r + 3.5, 0, Math.PI * 2); g.stroke();
      }
      if ((showLabels && on) || n === this.sel || n === this.hover) {
        g.fillStyle = `rgba(${THEME.labelRgb},${on ? .85 : .3})`;
        g.font = `${n === this.sel || n === this.hover ? 600 : 400} 11px Inter, Segoe UI, sans-serif`;
        g.textAlign = 'center';
        g.fillText(n.name, n.x, n.y + n.r + 13);
        g.textAlign = 'left';
      }
      g.globalAlpha = 1;
    }
    this.updateCaption(t, tr, tt, curHop);
  }

  updateCaption(t, tr, tt, curHop) {
    let text;
    if (tr) {
      const hop = Math.min(curHop, tr.depth);
      const reached = tr.order.filter(n => tr.level.get(n.id) <= hop);
      const layers = [...new Set(tr.order.filter(n => tr.level.get(n.id) === hop).map(n => LAYERS[n.layer].short))];
      text = curHop > tr.depth
        ? `Trace from ${tr.start.name}: reached ${tr.order.length} files in ${tr.depth} hops`
        : `Trace from ${tr.start.name} · hop ${hop} of ${tr.depth} · ${reached.length} files reached` + (hop ? ` · now in ${layers.join(', ')}` : '');
    } else if (t < this.buildEnd - 0.6) {
      const i = clamp(Math.floor(t / this.RD), 0, this.rows.length - 1);
      const layer = this.rows[i];
      text = `Assembling layer ${i + 1} of ${this.rows.length}: ${LAYERS[layer].name}`;
    } else {
      text = `Live dependency flow · ${this.nodes.length} files · ${this.edges.length} imports · particles travel caller → dependency`;
    }
    if (text !== this._cap) { this.caption.textContent = text; this._cap = text; }
  }
}

function easeOutBack(x) { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); }
function roundRect(g, x, y, w, h, r) {
  g.beginPath();
  g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r);
  g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath();
}
function glow(g, x, y, r, color, a) {
  const grd = g.createRadialGradient(x, y, 0, x, y, r * 3);
  grd.addColorStop(0, rgba(color, a)); grd.addColorStop(1, rgba(color, 0));
  g.fillStyle = grd; g.beginPath(); g.arc(x, y, r * 3, 0, Math.PI * 2); g.fill();
  g.fillStyle = '#fff'; g.beginPath(); g.arc(x, y, r * 0.5, 0, Math.PI * 2); g.fill();
}
