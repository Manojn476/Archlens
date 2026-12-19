// App shell: loading data, tabs, side panel, insights and model views.
const $ = s => document.querySelector(s);
const state = { data: null, model: null, selected: null, last: null, tab: 'diagram', byId: new Map(), boxById: new Map(), sysById: new Map(), sysLinkById: new Map(), epById: new Map() };
const anim = new AnimView($('#anim'), $('#animWrap'), $('#caption'), $('#tooltip'), sel => select(sel));

async function api(path, body) {
  const res = await reachServer(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  const json = await res.json().catch(() => ({ error: res.statusText }));
  if (!res.ok) throw new Error(json.error || res.statusText);
  return json;
}

let toastTimer;
function toast(msg, isError) {
  const t = $('#toast');
  t.textContent = msg; t.hidden = false; t.classList.toggle('error', !!isError);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, isError ? 6000 : 3500);
}
function loading(on, text) { $('#loading').hidden = !on; if (text) $('#loadingText').textContent = text; }

// ---- loading a project ----------------------------------------------------
async function analyze(req) {
  await runJob('Scanning, classifying and resolving imports…',
    () => api('/api/analyze', { path: req.path }));
}

// Runs one load job (path or upload) and shows the result.
async function runJob(message, job) {
  loading(true, message);
  try {
    const data = await job(msg => loading(true, msg));
    // uploads are stored on the server, so re-analysis (after a correction) goes by that path
    const req = { path: data.project.root };
    state.last = req;
    setData(data);
    if (!document.body.classList.contains('hosted')) localStorage.setItem('archlens.last', JSON.stringify(req));
    if (data.project.uploaded) toast(`Uploaded “${data.project.name}”: ${data.project.files} source files analyzed`);
  } catch (e) {
    toast(e.message, true);
  } finally {
    loading(false);
  }
}

function uploadFolderEntries(picked) {
  if (picked) runJob(`Reading “${picked.name}”…`, progress => Upload.sendFiles(picked.name, picked.entries, progress));
}
function uploadZip(file) {
  if (file) runJob(`Uploading ${file.name}…`, progress => Upload.sendZip(file, progress));
}

function setData(d) {
  const keepSel = state.data && state.data.project.root === d.project.root ? state.selected : null;
  state.data = d;
  state.byId = new Map(d.nodes.map(n => [n.id, n]));
  state.boxById = new Map(d.boxes.map(b => [b.id, b]));
  const sys = d.system && !d.system.error ? d.system : null;
  state.sysById = new Map((sys?.nodes || []).map(n => [n.id, n]));
  state.sysLinkById = new Map((sys?.links || []).map(l => [l.id, l]));
  state.epById = new Map((sys?.endpoints || []).map(e => [e.id, e]));
  state.selected = keepSel && (state.byId.has(keepSel.id) || state.boxById.has(keepSel.id) || state.sysById.has(keepSel.id) || state.sysLinkById.has(keepSel.id)) ? keepSel : null;
  $('#pathInput').value = d.project.uploaded ? '' : d.project.root;
  $('#empty').hidden = true;
  renderLegend();
  renderDiagram();
  fillEndpoints();
  renderSystem();
  anim.setData(d, { tests: $('#aTests').checked });
  if (state.selected?.type === 'file') anim.select(state.selected.id);
  renderInsights();
  renderDetails();
  if (d.project.truncated) toast('Large project: only the first 4000 source files were analyzed.');
}

function renderDiagram() {
  if (!state.data) return;
  Diagram.render($('#diagram'), state.data, { tests: $('#dTests').checked, external: $('#dExt').checked, fit: $('#dFit').checked }, sel => select(sel));
  Diagram.select(state.selected?.type === 'box' ? state.selected.id : null);
}

// ---- system design ------------------------------------------------------------
function renderSystem() {
  if (!state.data) return;
  const sys = state.data.system;
  const ok = SysView.render($('#sysdiagram'), state.data, { labels: $('#sLabels').checked, fit: $('#sFit').checked }, sel => select(sel));
  const empty = $('#sysEmpty');
  empty.hidden = ok;
  if (!ok) empty.textContent = sys?.error ? `The system view could not be built: ${sys.error}` : 'No runnable parts were found in this project.';
  syncSysButtons();
  if (state.tab !== 'system') SysView.pause();
}

const epLabel = e => `${e.method} ${e.path}`;
function fillEndpoints() {
  const sel = $('#sEndpoint'), sys = state.data?.system;
  const eps = sys && !sys.error ? sys.endpoints : [];
  const byUnit = {};
  eps.forEach(e => (byUnit[e.unit] ||= []).push(e));
  sel.innerHTML = eps.length ? Object.entries(byUnit).map(([u, list]) => `<optgroup label="${esc(state.sysById.get(u)?.name || u)}">${list.map(e => `<option value="${esc(e.id)}">${esc(epLabel(e))}${e.callers.length ? '' : '  (no caller)'}</option>`).join('')}</optgroup>`).join('')
    : '<option>No endpoints found</option>';
  sel.disabled = !eps.length;
  $('#sTrace').disabled = !eps.length;
  const best = eps.find(e => e.callers.length && e.touches.length) || eps.find(e => e.callers.length) || eps[0];
  if (best) sel.value = best.id;
}

function syncSysButtons() {
  $('#sFlow').classList.toggle('on', SysView.flowing);
  $('#sFlow').textContent = SysView.flowing ? 'Stop animation' : 'Animate';
  $('#sTrace').textContent = SysView.tracing ? 'Stop' : 'Trace';
}

function traceEndpoint(id) {
  const ep = state.epById.get(id);
  if (!ep) return;
  if (state.tab !== 'system') showTab('system');
  $('#sEndpoint').value = id;
  if (!SysView.startTrace(ep, syncSysButtons)) toast('Nothing to trace for this endpoint', true);
  syncSysButtons();
}

// ---- selection --------------------------------------------------------------
function select(sel) {
  state.selected = sel;
  if (sel) setSide(true); // a selection shows its details, so open the panel if it was hidden
  Diagram.select(sel?.type === 'box' ? sel.id : sel?.type === 'file' ? boxOf(sel.id) : null);
  SysView.select(sel?.type === 'sys' ? sel : null);
  anim.select(sel?.type === 'file' ? sel.id : null);
  renderDetails();
}
const boxOf = id => { const n = state.byId.get(id); return n ? n.layer + '|' + n.comp : null; };
function selectFile(id) { if (state.byId.has(id)) select({ type: 'file', id }); }
document.addEventListener('click', ev => {
  const a = ev.target.closest('[data-file]');
  if (a) { ev.preventDefault(); selectFile(a.dataset.file); }
});

// ---- header / legend --------------------------------------------------------
function renderLegend() {
  const d = state.data;
  const total = d.nodes.length || 1;
  const rows = ORDER.filter(l => d.layers[l]);
  const p = d.project;
  $('#legend').innerHTML = `<section>
    <div class="d-title" style="font-size:13.5px;margin-bottom:2px">${esc(p.name)}${p.uploaded ? ' <span class="up-badge">uploaded</span>' : ''}</div>
    <div class="small-note" style="margin-bottom:10px">${p.files} files · ${fmt(p.loc)} lines · ${p.edges} imports · ${esc(Object.keys(p.languages).slice(0, 2).join(', '))}</div>
    <h3>Layers (classified)</h3>
    <div class="legend-bar">${rows.map(l => `<div style="width:${d.layers[l].files / total * 100}%;background:${LAYERS[l].color}" title="${LAYERS[l].name}"></div>`).join('')}</div>
    ${rows.map(l => `<div class="legend-row"><span class="dot" style="background:${LAYERS[l].color}"></span><span>${LAYERS[l].name}</span>
      <span class="n">${d.layers[l].files} · ${fmt(d.layers[l].loc)} ln</span></div>`).join('')}
    <div class="small-note" style="margin-top:8px">Average model confidence <b>${pct(d.project.avgConfidence)}</b>.
    Select a file to see why it was placed in its layer and to correct it.</div>
  </section>`;
}

// ---- side panel details -----------------------------------------------------
function fileItem(id, extra = '') {
  const n = state.byId.get(id);
  const color = n ? LAYERS[n.layer].color : '#64748b';
  return `<li data-file="${esc(id)}"><span class="dot" style="background:${color}"></span>${esc(id)}${extra ? `<span class="muted">${extra}</span>` : ''}</li>`;
}

function renderDetails() {
  const box = $('#details');
  const d = state.data;
  if (!d) { box.innerHTML = ''; return; }
  const sel = state.selected;
  if (sel?.type === 'sys') { box.innerHTML = sysNodeHtml(state.sysById.get(sel.id)); wireSysPanel(box); return; }
  if (sel?.type === 'syslink') { box.innerHTML = sysLinkHtml(state.sysLinkById.get(sel.id)); wireSysPanel(box); return; }
  if (!sel && state.tab === 'system' && d.system && !d.system.error) { box.innerHTML = sysSummaryHtml(d.system); wireSysPanel(box); return; }
  if (!sel) {
    box.innerHTML = `<section><h3>Technology stack</h3>${techHtml(d.tech)}</section>
      <section><h3>Most depended-on files</h3>${d.insights.hotspots.length
        ? `<ul class="flist">${d.insights.hotspots.map(h => fileItem(h.id, h.fanIn + ' in')).join('')}</ul>`
        : '<div class="muted small-note">No internal imports found.</div>'}</section>`;
    return;
  }
  if (sel.type === 'box') {
    const b = state.boxById.get(sel.id);
    if (!b) { box.innerHTML = ''; return; }
    const c = LAYERS[b.layer].color;
    const files = new Set(b.files);
    const outs = new Map(), ins = new Map();
    d.edges.forEach(e => {
      if (files.has(e.s) && !files.has(e.t)) { const k = boxOf(e.t); outs.set(k, (outs.get(k) || 0) + 1); }
      if (files.has(e.t) && !files.has(e.s)) { const k = boxOf(e.s); ins.set(k, (ins.get(k) || 0) + 1); }
    });
    const boxLink = ([k, n]) => {
      const [layer, comp] = k.split('|');
      return `<li data-box="${esc(k)}"><span class="dot" style="background:${LAYERS[layer].color}"></span>${esc(compLabel(comp))} <span class="muted">${LAYERS[layer].short} · ${n}</span></li>`;
    };
    box.innerHTML = `<section>
        <div class="d-title">${esc(compLabel(b.comp))}</div>
        <div class="d-path">${esc(b.comp)}</div>
        <div style="margin-top:10px"><span class="badge" style="color:${c};border-color:${rgba(c, .5)};background:${rgba(c, .1)}">${LAYERS[b.layer].name}</span></div>
        <div class="kv"><div><span>Files</span><b>${b.files.length}</b></div><div><span>Lines</span><b>${fmt(b.loc)}</b></div>
          <div><span>Uses</span><b>${outs.size}</b></div><div><span>Used by</span><b>${ins.size}</b></div></div>
      </section>
      <section><h3>Files</h3><ul class="flist">${b.files.map(f => fileItem(f, pct(state.byId.get(f).conf))).join('')}</ul></section>
      <section><h3>Depends on</h3>${outs.size ? `<ul class="flist">${[...outs].sort((a, b) => b[1] - a[1]).map(boxLink).join('')}</ul>` : '<div class="muted small-note">Nothing inside the project.</div>'}</section>
      <section><h3>Used by</h3>${ins.size ? `<ul class="flist">${[...ins].sort((a, b) => b[1] - a[1]).map(boxLink).join('')}</ul>` : '<div class="muted small-note">Not imported by other components.</div>'}</section>`;
    box.querySelectorAll('[data-box]').forEach(li => li.onclick = () => select({ type: 'box', id: li.dataset.box }));
    return;
  }
  const n = state.byId.get(sel.id);
  if (!n) { box.innerHTML = ''; return; }
  const c = LAYERS[n.layer].color;
  const outs = d.edges.filter(e => e.s === n.id), ins = d.edges.filter(e => e.t === n.id);
  const probs = ORDER.map(l => [l, n.probs[l] || 0]).sort((a, b) => b[1] - a[1]);
  box.innerHTML = `<section>
      <div class="d-title">${esc(n.name)}</div>
      <div class="d-path">${esc(n.id)}</div>
      <div style="margin-top:10px;display:flex;gap:8px;align-items:center">
        <span class="badge" style="color:${c};border-color:${rgba(c, .5)};background:${rgba(c, .1)}">${LAYERS[n.layer].name}</span>
        <span class="muted" style="font-size:12px">${pct(n.conf)} confidence</span></div>
      <div class="kv"><div><span>Lines</span><b>${n.loc}</b></div><div><span>In</span><b>${n.fanIn}</b></div>
        <div><span>Out</span><b>${n.fanOut}</b></div><div><span>Lang</span><b style="font-size:12px">${esc(n.lang)}</b></div></div>
    </section>
    <section><h3>Model output</h3>
      ${probs.map(([l, p]) => `<div class="prob"><span>${LAYERS[l].short}</span><div class="track"><div class="fill" style="width:${p * 100}%;background:${LAYERS[l].color}"></div></div><span class="v">${pct(p)}</span></div>`).join('')}
    </section>
    <section><h3>Why ${LAYERS[n.layer].short}</h3>
      ${n.why.length ? `<div class="chips">${n.why.map(w => `<span class="chip" title="log-likelihood ratio vs. the runner-up layer">${esc(w.feature)}<small>+${w.weight}</small></span>`).join('')}</div>`
        : '<div class="muted small-note">No strong evidence; the prior decided.</div>'}
      <div class="small-note" style="margin-top:8px">Evidence = features whose learned likelihood favours this layer over the runner-up.</div>
    </section>
    <section class="local-only"><h3>Teach the model</h3>
      <div class="small-note" style="margin-bottom:8px">Wrong layer? Pick the right one. The correction is stored as a labeled example and the model retrains.</div>
      <div class="teach"><select id="teachSel">${ORDER.map(l => `<option value="${l}" ${l === n.layer ? 'selected' : ''}>${LAYERS[l].name}</option>`).join('')}</select>
      <button id="teachBtn" class="small primary">Retrain</button></div>
    </section>
    <section><h3>Imports (${outs.length})</h3>${outs.length ? `<ul class="flist">${outs.map(e => fileItem(e.t, e.v ? `<span style="color:${THEME.violation}">upward</span>` : '')).join('')}</ul>` : '<div class="muted small-note">No project imports.</div>'}
      ${n.externals.length ? `<div class="chips" style="margin-top:8px">${n.externals.map(x => `<span class="chip">${esc(x)}</span>`).join('')}</div>` : ''}</section>
    <section><h3>Imported by (${ins.length})</h3>${ins.length ? `<ul class="flist">${ins.map(e => fileItem(e.s)).join('')}</ul>` : '<div class="muted small-note">Nothing imports this file.</div>'}</section>`;
  $('#teachBtn').onclick = () => teach(n.id, $('#teachSel').value);
}

// ---- side panel: system design -----------------------------------------------------
function fileRef(file, line) {
  if (!file) return '';
  const label = esc(file) + (line ? ':' + line : '');
  return state.byId.has(file) ? `<a data-file="${esc(file)}">${label}</a>` : `<span>${label}</span>`;
}
function evidenceHtml(list) {
  if (!list?.length) return '<div class="muted small-note">No direct evidence recorded.</div>';
  return `<ul class="ev">${list.map(e => `<li>${esc(e.text)}${e.file ? `<span class="src">${fileRef(e.file, e.line)}</span>` : ''}</li>`).join('')}</ul>`;
}
const sysName = id => esc(state.sysById.get(id)?.name || id);
function sysChip(id) {
  const n = state.sysById.get(id);
  return n ? `<span data-sys="${esc(id)}" style="color:${sysColor(n)};border-color:${rgba(sysColor(n), .45)}">${esc(n.name)}</span>` : '';
}
function epItem(e) {
  return `<li data-ep="${esc(e.id)}" title="Trace this request"><span class="meth ${esc(e.method)}">${esc(e.method)}</span><span class="p">${esc(e.path)}</span>
    <span class="n">${e.callers.length ? e.callers.length + ' caller' + (e.callers.length > 1 ? 's' : '') : '–'}</span></li>`;
}
function linkRow(l, other) {
  const n = state.sysById.get(other);
  return `<li data-link="${esc(l.id)}"><span class="dot" style="background:${n ? sysColor(n) : '#64748b'}"></span>${esc(n?.name || other)}<span class="muted">${esc(l.label)}${l.unresolved ? ' · inferred' : ''}</span></li>`;
}
function badgeHtml(n) {
  const c = sysColor(n);
  return `<span class="badge" style="color:${c};border-color:${rgba(c, .5)};background:${rgba(c, .1)}">${esc(n.kindName || n.sub || n.kind)}</span>`;
}

function sysNodeHtml(n) {
  if (!n) return '';
  const sys = state.data.system;
  const outs = sys.links.filter(l => l.s === n.id), ins = sys.links.filter(l => l.t === n.id);
  const head = `<section><div class="d-title">${esc(n.name)}</div>${n.dir != null ? `<div class="d-path">${esc(n.dir || '(project root)')}</div>` : ''}
    <div style="margin-top:10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">${badgeHtml(n)}${n.sub && n.type !== 'resource' ? `<span class="muted" style="font-size:12px">${esc(n.sub)}</span>` : ''}</div>`;
  if (n.type === 'unit') {
    const total = Object.values(n.layers || {}).reduce((a, b) => a + b, 0) || 1;
    const mix = ORDER.filter(l => n.layers?.[l]).map(l => `<div style="width:${n.layers[l] / total * 100}%;background:${LAYERS[l].color}" title="${LAYERS[l].name}: ${n.layers[l]}"></div>`).join('');
    const eps = sys.endpoints.filter(e => e.unit === n.id);
    return head + `<div class="kv"><div><span>Files</span><b>${n.files.length}</b></div><div><span>Lines</span><b>${fmt(n.loc)}</b></div>
        <div><span>Routes</span><b>${n.routes.length}</b></div><div><span>Calls</span><b>${n.calls}</b></div></div>
        ${n.tags?.length ? `<div class="chips" style="margin-top:8px">${n.tags.map(t => `<span class="chip">${esc(t)}</span>`).join('')}</div>` : ''}
        ${n.ports?.length ? `<div class="small-note" style="margin-top:6px">Ports: ${n.ports.join(', ')}</div>` : ''}</section>
      <section><h3>Why it is here</h3>${evidenceHtml(n.evidence)}${n.implied ? '<div class="small-note" style="margin-top:6px">Implied: the code defines background tasks, but no separate process is declared for them.</div>' : ''}</section>
      ${mix ? `<section><h3>Layer mix (classifier)</h3><div class="layer-mix">${mix}</div><div class="small-note">${ORDER.filter(l => n.layers?.[l]).map(l => `${LAYERS[l].short} ${n.layers[l]}`).join(' · ')}</div></section>` : ''}
      ${eps.length ? `<section><h3>Endpoints (${eps.length}) · click to trace</h3><ul class="eplist">${eps.map(epItem).join('')}</ul></section>` : ''}
      <section><h3>Talks to (${outs.length})</h3>${outs.length ? `<ul class="flist">${outs.map(l => linkRow(l, l.t)).join('')}</ul>` : '<div class="muted small-note">Nothing outgoing.</div>'}</section>
      <section><h3>Called by (${ins.length})</h3>${ins.length ? `<ul class="flist">${ins.map(l => linkRow(l, l.s)).join('')}</ul>` : '<div class="muted small-note">Nothing incoming.</div>'}</section>
      ${n.libraries?.length ? `<section><h3>Shared code it imports</h3><div class="chips">${n.libraries.map(x => `<span class="chip">${esc(x)}</span>`).join('')}</div></section>` : ''}`;
  }
  if (n.type === 'resource') {
    const eps = sys.endpoints.filter(e => e.touches.includes(n.id));
    return head + `${n.sub ? `<div class="small-note" style="margin-top:6px">${esc(n.sub)}</div>` : ''}</section>
      <section><h3>How it was found</h3>${evidenceHtml(n.evidence)}</section>
      <section><h3>Used by (${ins.length})</h3>${ins.length ? `<ul class="flist">${ins.map(l => linkRow(l, l.s)).join('')}</ul>` : '<div class="muted small-note">Configured, but no code was found using it.</div>'}</section>
      ${outs.length ? `<section><h3>Forwards to</h3><ul class="flist">${outs.map(l => linkRow(l, l.t)).join('')}</ul></section>` : ''}
      ${eps.length ? `<section><h3>Endpoints that reach it (${eps.length})</h3><ul class="eplist">${eps.map(epItem).join('')}</ul></section>` : ''}`;
  }
  return head + `</section><section><h3>Enters through</h3><ul class="flist">${outs.map(l => linkRow(l, l.t)).join('')}</ul></section>`;
}

function sysLinkHtml(l) {
  if (!l) return '';
  const eps = (l.endpoints || []);
  return `<section><div class="d-title">${sysName(l.s)} → ${sysName(l.t)}</div>
      <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap"><span class="badge" style="color:var(--accent-text);border-color:var(--accent-line)">${esc(l.label)}</span>
      ${l.async ? '<span class="chip">asynchronous</span>' : ''}${l.unresolved ? '<span class="chip" title="Not every request on this arrow matched a route">inferred</span>' : ''}</div>
      ${l.via?.length ? `<div class="small-note" style="margin-top:8px">Passes through to: ${l.via.map(sysName).join(', ')}</div>` : ''}
      <div class="chips" style="margin-top:8px"><span class="chip linkish" data-sys="${esc(l.s)}">${sysName(l.s)}</span><span class="chip linkish" data-sys="${esc(l.t)}">${sysName(l.t)}</span></div></section>
    ${eps.length ? `<section><h3>Requests (${eps.length})</h3><ul class="eplist">${eps.map(x => { const [m, ...rest] = x.split(' '); return `<li><span class="meth ${esc(m)}">${esc(m)}</span><span class="p">${esc(rest.join(' '))}</span></li>`; }).join('')}</ul></section>` : ''}
    <section><h3>Evidence</h3>${evidenceHtml(l.evidence)}</section>`;
}

function checkHtml(c) {
  return `<div class="check ${c.level}"><b>${esc(c.title)}</b><div class="d">${esc(c.detail)}</div>
    ${c.refs.length ? `<div class="refs">${c.refs.map(sysChip).join('')}</div>` : ''}
    ${c.items.length ? `<details><summary>${c.items.length} place${c.items.length > 1 ? 's' : ''}</summary><div class="items">${c.items.map(i => `<div>${esc(i.text)} · ${fileRef(i.file, i.line)}</div>`).join('')}</div></details>` : ''}</div>`;
}

function sysSummaryHtml(sys) {
  const warn = sys.checks.filter(c => c.level === 'warn').length;
  const sm = sys.summary;
  return `<section><h3>System at a glance</h3>
      <div class="kv"><div><span>Parts</span><b>${sm.units}</b></div><div><span>Stores</span><b>${sys.nodes.filter(n => n.tier === 'data' || n.tier === 'messaging').length}</b></div>
        <div><span>External</span><b>${sys.nodes.filter(n => n.tier === 'external').length}</b></div><div><span>Routes</span><b>${sm.endpoints}</b></div></div>
      <div class="small-note" style="margin-top:8px">${sm.totalCalls ? `${sm.matchedCalls} of ${sm.totalCalls} client calls matched to a route. ` : ''}Boxes come from manifests, Dockerfiles, docker-compose and Procfiles; their roles from the frameworks used and the classifier's layer mix. Click anything to see the evidence.</div></section>
    <section><h3>Design review · ${warn} to look at</h3>${sys.checks.length ? sys.checks.map(checkHtml).join('') : '<div class="none">Nothing to flag.</div>'}</section>
    ${sys.libraries.length ? `<section><h3>Shared libraries (not drawn)</h3><ul class="flist">${sys.libraries.map(x => `<li><span class="dot" style="background:var(--faint)"></span>${esc(x.dir)}<span class="muted">${x.usedBy.join(', ') || 'unused'}</span></li>`).join('')}</ul></section>` : ''}`;
}

function wireSysPanel(root) {
  root.querySelectorAll('[data-sys]').forEach(e => e.onclick = ev => { ev.stopPropagation(); select({ type: 'sys', id: e.dataset.sys }); });
  root.querySelectorAll('[data-link]').forEach(e => e.onclick = () => select({ type: 'syslink', id: e.dataset.link }));
  root.querySelectorAll('[data-ep]').forEach(e => e.onclick = () => traceEndpoint(e.dataset.ep));
}

function techHtml(tech) {
  if (!tech.length) return '<div class="muted small-note">No known frameworks detected.</div>';
  const groups = {};
  tech.forEach(t => (groups[t.category] ||= []).push(t));
  return Object.entries(groups).map(([cat, ts]) => `<div class="tech-group"><div class="cat">${esc(cat)}</div>
    <div class="chips">${ts.map(t => `<span class="chip" title="found in ${esc(t.source)}">${esc(t.name)}</span>`).join('')}</div></div>`).join('');
}

async function teach(file, label) {
  const btn = $('#teachBtn');
  btn.disabled = true; btn.textContent = 'Training…';
  try {
    const m = await api('/api/feedback', { root: state.data.project.root, file, label });
    state.model = m;
    toast(`Retrained on ${m.meta.seedSamples} seed + ${m.meta.userSamples} of your examples · CV accuracy ${pct(m.meta.cv.accuracy)}`);
    renderModel();
    await analyze(state.last);
    selectFile(file);
  } catch (e) {
    toast(e.message, true);
  } finally {
    if (btn.isConnected) { btn.disabled = false; btn.textContent = 'Retrain'; }
  }
}

// ---- insights tab -----------------------------------------------------------
function renderInsights() {
  const d = state.data, ins = d.insights, p = d.project;
  const link = id => `<a data-file="${esc(id)}">${esc(id)}</a>`;
  const nodeLayer = id => { const n = state.byId.get(id); return n ? `<span style="color:${LAYERS[n.layer].color}">${LAYERS[n.layer].short}</span>` : ''; };
  const maxIn = Math.max(1, ...ins.hotspots.map(h => h.fanIn));
  const total = d.nodes.length || 1;
  $('#insights').innerHTML = `
    <div class="tiles">
      <div class="tile"><span>Source files</span><b>${p.files}</b><small>${fmt(p.loc)} lines</small></div>
      <div class="tile"><span>Internal imports</span><b>${p.edges}</b><small>${d.externals.length} external packages</small></div>
      <div class="tile"><span>Components</span><b>${ins.coupling.length}</b><small>${d.boxes.length} component × layer boxes</small></div>
      <div class="tile ${ins.cycleCount ? 'bad' : 'good'}"><span>Dependency cycles</span><b>${ins.cycleCount}</b><small>strongly connected groups</small></div>
      <div class="tile ${ins.violationCount ? 'bad' : 'good'}"><span>Layer violations</span><b>${ins.violationCount}</b><small>imports pointing up the stack</small></div>
      <div class="tile"><span>Model confidence</span><b>${pct(p.avgConfidence)}</b><small>${ins.lowConfidence.length} files below 60%</small></div>
    </div>
    <div class="grid">
      <div class="card">
        <h2>Layer distribution</h2><div class="sub">Share of files the classifier put in each layer.</div>
        <table><tr><th>Layer</th><th class="num">Files</th><th class="num">Lines</th><th style="width:40%"></th></tr>
        ${ORDER.filter(l => d.layers[l]).map(l => `<tr><td><span style="color:${LAYERS[l].color}">●</span> ${LAYERS[l].name}</td>
          <td class="num">${d.layers[l].files}</td><td class="num">${fmt(d.layers[l].loc)}</td>
          <td><div class="bar" style="width:${d.layers[l].files / total * 100}%;background:${LAYERS[l].color}"></div></td></tr>`).join('')}</table>
      </div>
      <div class="card"><h2>Technology stack</h2><div class="sub">Matched against a built-in package and file-marker database.</div>${techHtml(d.tech)}</div>
      <div class="card">
        <h2>Dependency cycles</h2><div class="sub">Groups of files that import each other in a loop (Tarjan's algorithm). Cycles make code hard to change and test in isolation.</div>
        ${ins.cycles.length ? ins.cycles.map(c => `<div class="cycle">${c.map(link).join('<span class="arrow">⇄</span>')}</div>`).join('') : '<div class="none">No cycles found.</div>'}
      </div>
      <div class="card">
        <h2>Layer violations</h2><div class="sub">A lower layer importing a higher one, e.g. data → business logic, or utilities → anything above.</div>
        ${ins.violations.length ? `<table>${ins.violations.map(v => `<tr><td class="mono">${link(v.s)}<br>${nodeLayer(v.s)} → ${nodeLayer(v.t)} ${link(v.t)}</td></tr>`).join('')}</table>`
          : '<div class="none">No upward dependencies.</div>'}
      </div>
      <div class="card">
        <h2>Hotspots</h2><div class="sub">Most imported files. A change here ripples furthest.</div>
        <table>${ins.hotspots.map(h => `<tr class="click" data-file="${esc(h.id)}"><td class="mono">${esc(h.id)}</td><td class="num">${h.fanIn}</td>
          <td style="width:30%"><div class="bar" style="width:${h.fanIn / maxIn * 100}%"></div></td></tr>`).join('') || '<tr><td class="muted">No internal imports.</td></tr>'}</table>
      </div>
      <div class="card">
        <h2>Needs review</h2><div class="sub">Files the model is least sure about. Correcting them teaches the model.</div>
        ${ins.lowConfidence.length ? `<table>${ins.lowConfidence.map(id => { const n = state.byId.get(id); return `<tr class="click" data-file="${esc(id)}"><td class="mono">${esc(id)}</td><td>${nodeLayer(id)}</td><td class="num">${pct(n.conf)}</td></tr>`; }).join('')}</table>`
          : '<div class="none">Every file is above 60% confidence.</div>'}
      </div>
      <div class="card wide">
        <h2>Component coupling</h2><div class="sub">Ca = components that depend on this one · Ce = components this one depends on · Instability I = Ce / (Ca + Ce). Near 0 = stable foundation, near 1 = free to change.</div>
        <table><tr><th>Component</th><th class="num">Files</th><th class="num">Ca</th><th class="num">Ce</th><th class="num">I</th><th style="width:30%"></th></tr>
        ${ins.coupling.map(c => `<tr><td class="mono">${esc(c.comp)}</td><td class="num">${c.files}</td><td class="num">${c.ca}</td><td class="num">${c.ce}</td>
          <td class="num">${c.instability ?? '–'}</td><td>${c.instability == null ? '' : `<div class="bar" style="width:${Math.max(2, c.instability * 100)}%;background:${c.instability > 0.7 ? '#f472b6' : c.instability < 0.3 ? '#34d399' : '#7c9cff'}"></div>`}</td></tr>`).join('')}</table>
      </div>
      ${ins.orphans.length ? `<div class="card"><h2>Isolated files</h2><div class="sub">No imports in or out (tests and config excluded). Possibly dead code, or loaded dynamically.</div>
        <ul class="flist">${ins.orphans.map(id => fileItem(id)).join('')}</ul></div>` : ''}
      <div class="card"><h2>Largest files</h2><div class="sub">By non-empty lines.</div>
        <ul class="flist">${ins.largest.map(l => fileItem(l.id, l.loc + ' ln')).join('')}</ul></div>
      ${systemInsightsHtml(d.system)}
    </div>`;
  wireSysPanel($('#insights'));
}

function systemInsightsHtml(sys) {
  if (!sys || sys.error) return '';
  const name = id => esc(state.sysById.get(id)?.name || id);
  return `<div class="card wide"><h2>System design review</h2><div class="sub">Rule-based checks on the runtime picture (System design tab).</div>
      <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px">${sys.checks.map(checkHtml).join('') || '<div class="none">Nothing to flag.</div>'}</div></div>
    ${sys.endpoints.length ? `<div class="card wide"><h2>API endpoints (${sys.endpoints.length})</h2><div class="sub">Routes found in server code, the client calls matched to them, and the data stores each one reaches through its imports. Click a row to trace it.</div>
      <table><tr><th>Method</th><th>Path</th><th>Service</th><th>Called by</th><th>Reaches</th><th>Defined in</th></tr>
      ${sys.endpoints.map(e => `<tr class="click" data-ep="${esc(e.id)}"><td><span class="meth ${esc(e.method)}">${esc(e.method)}</span></td><td class="mono">${esc(e.path)}</td><td>${name(e.unit)}</td>
        <td>${[...new Set(e.callers.map(c => c.unit))].map(name).join(', ') || '<span class="muted">–</span>'}</td><td>${e.touches.map(name).join(', ') || '<span class="muted">–</span>'}</td>
        <td class="mono">${esc(e.file)}:${e.line}</td></tr>`).join('')}</table></div>` : ''}`;
}

// ---- model tab --------------------------------------------------------------
async function loadModel() {
  try { state.model = await api('/api/model'); renderModel(); } catch (e) { toast(e.message, true); }
}

function renderModel() {
  const m = state.model;
  if (!m) return;
  const meta = m.meta, cv = meta.cv, labels = m.labels;
  const cm = cv.confusion, maxCell = Math.max(...cm.flat());
  const cmHtml = (mat, max) => `<table class="cm"><tr><th></th>${labels.map(l => `<th style="color:${LAYERS[l].color}">${LAYERS[l].short}</th>`).join('')}</tr>
    ${mat.map((row, i) => `<tr><th style="text-align:right;color:${LAYERS[labels[i]].color}">${LAYERS[labels[i]].short}</th>${row.map((v, j) => {
      const a = v ? 0.12 + 0.88 * Math.sqrt(v / max) : 0;
      const col = i === j ? THEME.accentRgb : THEME.badRgb;
      return `<td style="background:rgba(${col},${a.toFixed(2)});color:${a > 0.55 ? THEME.cellInk : THEME.cellText}">${v || ''}</td>`;
    }).join('')}</tr>`).join('')}</table>`;
  $('#modelView').innerHTML = `
    <div class="tiles">
      <div class="tile good"><span>Cross-validation accuracy</span><b>${pct(cv.accuracy)}</b><small>5-fold, ${cv.n} examples</small></div>
      <div class="tile"><span>Macro F1</span><b>${cv.macro_f1.toFixed(3)}</b><small>log loss ${cv.log_loss}</small></div>
      <div class="tile"><span>Training examples</span><b>${fmt(meta.seedSamples + meta.userSamples)}</b><small>${meta.seedSamples} seed + ${meta.userSamples} yours (×${meta.userWeight})</small></div>
      <div class="tile"><span>Vocabulary</span><b>${fmt(meta.vocabulary)}</b><small>path and code tokens</small></div>
      <div class="tile"><span>Last trained</span><b style="font-size:15px;margin-top:10px">${esc(meta.trainedAt)}</b><small>${meta.trainSeconds}s</small></div>
    </div>
    <div class="grid">
      <div class="card">
        <h2>How it works</h2>
        <div class="sub" style="line-height:1.65">
          <b>${esc(meta.algorithm)}.</b> Each file becomes a bag of tokens: folder names, file-name words, suffixes like <code>.test</code> or <code>.controller</code>, the extension, and the 40 most frequent identifiers in its code.
          The model learns P(token | layer) from labeled examples and picks the layer with the highest posterior.
          Probabilities are softened by a temperature (k = ${meta.temperatureK}) that is fitted on cross-validation hold-out predictions, so confidence values track how often the model is actually right.<br><br>
          The seed corpus encodes naming and code conventions of common stacks, mixed with noise and cross-layer vocabulary. Your corrections are added on top with extra weight.
        </div>
        <button id="retrainBtn" class="small local-only">Retrain now</button>
      </div>
      <div class="card">
        <h2>Per-layer scores (cross-validation)</h2><div class="sub">Precision: how often a prediction of this layer is right. Recall: how many files of this layer are found.</div>
        <table><tr><th>Layer</th><th class="num">Precision</th><th class="num">Recall</th><th class="num">F1</th><th class="num">n</th></tr>
        ${labels.map(l => { const r = cv.per_class[l]; return `<tr><td><span style="color:${LAYERS[l].color}">●</span> ${LAYERS[l].name}</td><td class="num">${r.precision.toFixed(3)}</td><td class="num">${r.recall.toFixed(3)}</td><td class="num">${r.f1.toFixed(3)}</td><td class="num">${r.support}</td></tr>`; }).join('')}</table>
      </div>
      <div class="card"><h2>Confusion matrix (cross-validation)</h2><div class="sub">Rows = true layer, columns = predicted. The diagonal is correct.</div>${cmHtml(cm, maxCell)}</div>
      <div class="card wide"><h2>Strongest learned signals per layer</h2><div class="sub">Tokens with the highest likelihood ratio for a layer against its closest rival.</div>
        <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(250px,1fr))">
        ${labels.map(l => `<div class="feature-col"><h4><span style="color:${LAYERS[l].color}">●</span>${LAYERS[l].name}</h4>
          <div class="chips">${(meta.topFeatures[l] || []).map(f => `<span class="chip">${esc(f)}</span>`).join('')}</div></div>`).join('')}
        </div></div>
    </div>`;
  $('#retrainBtn').onclick = async () => {
    loading(true, 'Retraining…');
    try { state.model = await api('/api/retrain', {}); renderModel(); toast('Model retrained'); if (state.last) await analyze(state.last); }
    catch (e) { toast(e.message, true); } finally { loading(false); }
  };
}

// ---- tabs and controls ------------------------------------------------------
function showTab(name) {
  state.tab = name;
  document.querySelectorAll('.tabs > button').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.id === 'tab-' + name));
  $('#empty').hidden = !!state.data || name === 'model';
  if (name === 'animated' && state.data) { anim.resize(); if (!anim.fitted) anim.fit(); anim.start(); } else anim.stop();
  if (name === 'diagram' && state.data) renderDiagram();  // a hidden tab has no size to fit to
  if (name === 'system' && state.data) { renderSystem(); SysView.resume(); } else SysView.pause();
  if (state.data && !state.selected) renderDetails();
}
document.querySelectorAll('.tabs > button').forEach(b => b.onclick = () => showTab(b.dataset.tab));

$('#scanForm').onsubmit = ev => {
  ev.preventDefault();
  const path = $('#pathInput').value.trim();
  if (!path) { toast('Enter a folder path first', true); return; }
  analyze({ path });
};

// uploads: buttons, links in the empty state, and drag and drop anywhere on the page
const pickFolder = () => $('#folderInput').click();
const pickZip = () => $('#zipInput').click();
$('#uploadFolderBtn').onclick = pickFolder;
$('#uploadZipBtn').onclick = pickZip;
$('#emptyFolder').onclick = pickFolder;
$('#emptyZip').onclick = pickZip;
$('#folderInput').onchange = e => { uploadFolderEntries(Upload.fromFolderInput(e.target.files)); e.target.value = ''; };
$('#zipInput').onchange = e => { uploadZip(e.target.files[0]); e.target.value = ''; };
let dragDepth = 0;
const hasFiles = ev => [...(ev.dataTransfer?.types || [])].includes('Files');
window.addEventListener('dragenter', ev => { if (!hasFiles(ev)) return; ev.preventDefault(); dragDepth++; $('#dropOverlay').hidden = false; });
window.addEventListener('dragover', ev => { if (hasFiles(ev)) ev.preventDefault(); });
window.addEventListener('dragleave', ev => { if (!hasFiles(ev)) return; if (--dragDepth <= 0) { dragDepth = 0; $('#dropOverlay').hidden = true; } });
window.addEventListener('drop', async ev => {
  if (!hasFiles(ev)) return;
  ev.preventDefault();
  dragDepth = 0;
  $('#dropOverlay').hidden = true;
  try {
    const dropped = await Upload.fromDrop(ev.dataTransfer);
    if (dropped.zip) uploadZip(dropped.zip); else uploadFolderEntries(dropped);
  } catch (e) { toast(e.message, true); }
});
$('#dTests').onchange = renderDiagram;
$('#dExt').onchange = renderDiagram;
$('#dFit').onchange = renderDiagram;
$('#exportSvg').onclick = () => Diagram.exportSvg();
$('#exportPng').onclick = () => Diagram.exportPng();
let resizeTimer;
new ResizeObserver(() => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => state.tab === 'diagram' && renderDiagram(), 150); }).observe($('#diagramWrap'));
let sysResizeTimer, sysW = 0, sysH = 0;
new ResizeObserver(entries => {
  const { width, height } = entries[0].contentRect;
  if (Math.abs(width - sysW) < 8 && Math.abs(height - sysH) < 8) return;
  sysW = width; sysH = height;
  clearTimeout(sysResizeTimer);
  sysResizeTimer = setTimeout(() => state.tab === 'system' && !SysView.tracing && renderSystem(), 150);
}).observe($('#sysWrap'));
SysView.setCaption($('#sysCaption'));
$('#sFlow').onclick = () => { SysView.flowing ? SysView.stopFlow() : SysView.startFlow(); syncSysButtons(); };
$('#sTrace').onclick = () => { if (SysView.tracing) { SysView.stopTrace(); syncSysButtons(); } else traceEndpoint($('#sEndpoint').value); };
$('#sEndpoint').onchange = () => { if (SysView.tracing) traceEndpoint($('#sEndpoint').value); };
$('#sLabels').onchange = renderSystem;
$('#sFit').onchange = renderSystem;
$('#sExportSvg').onclick = () => SysView.exportSvg();
$('#sExportPng').onclick = () => SysView.exportPng();

const playBtn = $('#aPlay');
playBtn.onclick = () => { anim.playing = !anim.playing; playBtn.textContent = anim.playing ? 'Pause' : 'Play'; };
$('#aReplay').onclick = () => { anim.replay(); playBtn.textContent = 'Pause'; $('#aTrace').textContent = 'Trace flow'; };
$('#aTrace').onclick = () => {
  if (anim.trace) { anim.stopTrace(); $('#aTrace').textContent = 'Trace flow'; return; }
  const start = anim.startTrace(state.selected?.type === 'file' ? state.selected.id : null);
  if (start) { $('#aTrace').textContent = 'Stop trace'; playBtn.textContent = 'Pause'; }
};
$('#aSpeed').oninput = e => { anim.speed = +e.target.value; $('#aSpeedVal').textContent = e.target.value + '×'; };
$('#aTests').onchange = () => { if (state.data) { anim.setData(state.data, { tests: $('#aTests').checked }); anim.t = anim.buildEnd; } };
$('#aFit').onclick = () => anim.fit();
$('#aSnap').onclick = () => state.data && anim.snapshot(state.data.project.name + '-animated.png');

// ---- theme (light / dark) ---------------------------------------------------------
function syncThemeButtons() {
  const cur = document.documentElement.dataset.theme;
  document.querySelectorAll('[data-theme-set]').forEach(b => {
    b.classList.toggle('on', b.dataset.themeSet === cur);
    b.setAttribute('aria-checked', b.dataset.themeSet === cur);
  });
}
document.querySelectorAll('[data-theme-set]').forEach(b => b.onclick = () => {
  applyTheme(b.dataset.themeSet);
  syncThemeButtons();
  anim.recolor();
  if (state.data) { renderLegend(); renderDiagram(); renderSystem(); renderInsights(); renderDetails(); }
  renderModel();
});
syncThemeButtons();

// ---- side panel: drag to resize, collapse / expand ------------------------------------
const SIDE_MIN = 220, SIDE_MAX = 560;
function setSide(open) {
  document.body.classList.toggle('side-collapsed', !open);
  $('#sideToggle').classList.toggle('on', open);
  localStorage.setItem('archlens.sideOpen', open ? '1' : '0');
}
function setSideWidth(w) {
  w = clamp(Math.round(w), SIDE_MIN, Math.min(SIDE_MAX, window.innerWidth * 0.5));
  document.documentElement.style.setProperty('--side-w', w + 'px');
  localStorage.setItem('archlens.sideW', w);
}
$('#sideToggle').onclick = () => setSide(document.body.classList.contains('side-collapsed'));
(() => {
  const sp = $('#splitter');
  let drag = null;
  sp.addEventListener('pointerdown', ev => {
    if (document.body.classList.contains('side-collapsed')) { setSide(true); return; }
    drag = { x: ev.clientX, w: $('#side').getBoundingClientRect().width };
    sp.setPointerCapture(ev.pointerId);
    document.body.classList.add('resizing');
  });
  sp.addEventListener('pointermove', ev => {
    if (!drag) return;
    const w = drag.w + (drag.x - ev.clientX);
    if (w < SIDE_MIN - 60) { setSide(false); } else { if (document.body.classList.contains('side-collapsed')) setSide(true); setSideWidth(w); }
  });
  const end = () => { if (drag) { drag = null; document.body.classList.remove('resizing'); } };
  sp.addEventListener('pointerup', end);
  sp.addEventListener('pointercancel', end);
  sp.addEventListener('dblclick', () => setSide(document.body.classList.contains('side-collapsed')));
  const savedW = +localStorage.getItem('archlens.sideW');
  if (savedW) setSideWidth(savedW);
  setSide(localStorage.getItem('archlens.sideOpen') !== '0');
})();
document.addEventListener('keydown', ev => {
  if (ev.target.matches('input, select, textarea')) return;
  if (ev.key === 'Escape') { anim.stopTrace(); $('#aTrace').textContent = 'Trace flow'; SysView.stopTrace(); syncSysButtons(); select(null); }
  if (ev.key === ' ' && state.tab === 'animated') { ev.preventDefault(); playBtn.click(); }
});

// ---- boot -------------------------------------------------------------------
loadModel();
// A hosted copy only accepts uploads, so it neither shows path or retrain controls
// nor reopens the last project by its server path.
fetch('/api/config').then(r => r.json()).catch(() => ({})).then(cfg => {
  document.body.classList.toggle('hosted', !!cfg.hosted);
  if (cfg.hosted) { localStorage.removeItem('archlens.last'); return; }
  try {
    const last = JSON.parse(localStorage.getItem('archlens.last') || 'null');
    if (last) { if (last.path) $('#pathInput').value = last.path; analyze(last); }
  } catch { /* ignore */ }
});
