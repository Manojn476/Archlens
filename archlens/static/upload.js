// Uploading a project from the browser: folder picker, ZIP picker, drag and drop.
// Files are filtered here with the same rules as the server (analyzer.wanted), so
// node_modules, build output and binaries never leave the browser.
const Upload = (() => {
  // The filter rules come from the server. A failed load is retried on the next upload
  // instead of failing every upload until the page is reloaded.
  let rules = null, loadingRules = null;
  function rulesReady() {
    if (rules) return Promise.resolve();
    return loadingRules ||= reachServer('/api/config').then(r => r.json()).then(r => {
      rules = { ...r, codeExt: new Set(r.codeExt), skipDirs: new Set(r.skipDirs), names: new Set(r.names) };
    }).finally(() => { loadingRules = null; });
  }
  rulesReady().catch(() => {});

  function wanted(rel) {
    const parts = rel.split('/');
    for (const d of parts.slice(0, -1)) {
      if (rules.skipDirs.has(d) || (d.startsWith('.') && d !== '.github')) return false;
    }
    const name = parts[parts.length - 1];
    const dot = name.lastIndexOf('.');
    const ext = dot > 0 ? name.slice(dot).toLowerCase() : '';
    if (rules.codeExt.has(ext)) return !name.endsWith('.min.js') && !name.endsWith('.d.ts');
    if (rules.names.has(name) || ext === '.tf') return true;
    const low = rel.toLowerCase();
    if (ext === '.conf' && low.includes('nginx')) return true;
    return (ext === '.yml' || ext === '.yaml') && (low.startsWith('.github/workflows/') || low.includes('k8s/') || low.includes('kubernetes/'));
  }

  const mb = n => (n / 1048576).toFixed(n > 10485760 ? 0 : 1) + ' MB';
  // checked here because a server that refuses a body it has not read often looks like a dropped connection
  function tooBig(bytes, what) {
    if (rules.maxBody && bytes > rules.maxBody) {
      throw new Error(`${what} is ${mb(bytes)}; this server accepts up to ${mb(rules.maxBody)}. Leave out dependencies, build output and data files, or upload a smaller part of the project.`);
    }
  }

  // entries: [{ file: File, path: 'src/app.ts' }] relative to the project folder
  async function sendFiles(name, entries, progress) {
    await rulesReady();
    const keep = entries.filter(e => wanted(e.path) && e.file.size <= rules.maxBytes);
    const code = keep.filter(e => rules.codeExt.has(e.path.slice(e.path.lastIndexOf('.')).toLowerCase()));
    if (!code.length) throw new Error(`No source files found in “${name}” (${entries.length} files checked).`);
    const limited = keep.slice(0, rules.maxFiles * 2);
    progress(`Reading ${limited.length} source files from “${name}” (skipped ${entries.length - limited.length})…`);
    const files = [];
    for (let i = 0; i < limited.length; i += 200) {
      const chunk = await Promise.all(limited.slice(i, i + 200).map(async e => ({ path: e.path, content: await e.file.text() })));
      files.push(...chunk);
    }
    const body = JSON.stringify({ name, files });
    tooBig(new Blob([body]).size, `The upload of “${name}”`);
    progress(`Uploading ${files.length} files (${mb(body.length)}) and analyzing…`);
    return post('/api/upload', body, 'application/json');
  }

  async function sendZip(file, progress) {
    if (!/\.zip$/i.test(file.name)) throw new Error('Please choose a .zip file.');
    await rulesReady();
    tooBig(file.size, file.name);
    progress(`Uploading ${file.name} (${mb(file.size)}) and analyzing…`);
    return post('/api/upload-zip?name=' + encodeURIComponent(file.name), file, 'application/zip');
  }

  async function post(url, body, type) {
    const res = await reachServer(url, { method: 'POST', headers: { 'Content-Type': type }, body });
    const json = await res.json().catch(() => ({ error: res.statusText }));
    if (!res.ok) throw new Error(json.error || res.statusText);
    return json;
  }

  // <input webkitdirectory>: paths look like "my-app/src/main.ts"
  function fromFolderInput(fileList) {
    const files = [...fileList];
    if (!files.length) return null;
    const name = files[0].webkitRelativePath.split('/')[0] || 'project';
    return { name, entries: files.map(f => ({ file: f, path: f.webkitRelativePath.split('/').slice(1).join('/') || f.name })) };
  }

  // drag and drop: walk directory entries, skipping heavy folders without reading them
  async function fromDrop(dataTransfer) {
    // dropped items are only readable synchronously, inside the drop event: grab them before any await
    const items = [...dataTransfer.items].filter(i => i.kind === 'file');
    const roots = items.map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
    const plain = [...dataTransfer.files];
    const firstFile = plain[0];
    if (plain.length === 1 && /\.zip$/i.test(firstFile.name) && (!roots.length || roots[0].isFile)) return { zip: firstFile };
    await rulesReady();
    if (!roots.length) return { name: 'dropped-files', entries: plain.map(f => ({ file: f, path: f.name })) };
    const entries = [];
    const fileOf = entry => new Promise((res, rej) => entry.file(res, rej));
    const readAll = reader => new Promise((res, rej) => {
      const out = [];
      const next = () => reader.readEntries(batch => { if (!batch.length) res(out); else { out.push(...batch); next(); } }, rej);
      next();
    });
    async function walk(entry, prefix) {
      if (entry.isFile) { entries.push({ file: await fileOf(entry), path: prefix + entry.name }); return; }
      if (rules.skipDirs.has(entry.name) || (entry.name.startsWith('.') && entry.name !== '.github')) return;
      for (const child of await readAll(entry.createReader())) await walk(child, prefix + entry.name + '/');
    }
    if (roots.length === 1 && roots[0].isDirectory) {
      for (const child of await readAll(roots[0].createReader())) await walk(child, '');
      return { name: roots[0].name, entries };
    }
    for (const r of roots) await walk(r, '');
    return { name: 'dropped-files', entries };
  }

  return { sendFiles, sendZip, fromFolderInput, fromDrop };
})();
