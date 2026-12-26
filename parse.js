/* Lector de planillas PF ALBO: misma lógica que tools/parse.py (parse_sheet) + tools/sync.py (build).
   Recibe la hoja tal como se ve (getDisplayValues) y arma el plan del alumno. */
(function (root) {
  'use strict';
  const NOTE_RE = /^(cluster|opcion|opción|realiza|hace|control|colocar|recorda|recordá|\(|-|\*)/i;
  const isNum = v => typeof v === 'number';
  const isStr = v => typeof v === 'string';
  const fmtG = v => {
    if (Number.isInteger(v) && Math.abs(v) < 1e6) return String(v);
    let s = v.toPrecision(6);
    if (/e/.test(s)) {
      let [m, e] = s.split('e');
      if (m.includes('.')) m = m.replace(/\.?0+$/, '');
      const n = parseInt(e, 10);
      return m + 'e' + (n < 0 ? '-' : '+') + String(Math.abs(n)).padStart(2, '0');
    }
    return s.includes('.') ? s.replace(/\.?0+$/, '') : s;
  };
  const isCased = ch => ch.toLowerCase() !== ch.toUpperCase();
  const isUpper = s => { let c = false; for (const ch of s) { if (isCased(ch)) { if (ch !== ch.toUpperCase()) return false; c = true; } } return c; };
  const isLowerCh = ch => isCased(ch) && ch === ch.toLowerCase();
  const title = s => { let out = '', prev = false; for (const ch of s) { const c = isCased(ch); out += c ? (prev ? ch.toLowerCase() : ch.toUpperCase()) : ch; prev = c; } return out; };
  const capitalize = s => s ? s[0].toUpperCase() + s.slice(1).toLowerCase() : s;
  const iso = (y, m, d) => String(y).padStart(4, '0') + '-' + String(m).padStart(2, '0') + '-' + String(d).padStart(2, '0');
  const txt = v => v == null ? '' : isNum(v) ? fmtG(v) : String(v).trim();
  const raw = v => v == null ? '' : isNum(v) ? fmtG(v).replace('.', ',').trim() : String(v).trim();
  function numOrText(v) {
    if (v == null) return '';
    if (isNum(v)) return fmtG(v);
    let s = String(v).trim();
    if (['?', '-', 'x', '$', '*$'].includes(s)) return '';
    s = s.split('?').join('').trim();
    s = s.replace(/(?<=\d)\s*((kg|k|R|r)\.?)?(\s*c\/\s?[a-zA-Z]+\.?)?$/g, '');
    if ((s.match(/[A-Za-zÁÉÍÓÚáéíóúñ]/g) || []).length >= 3) return '';
    return /^\d+[.,]\d+$/.test(s) ? s.split(',').join('.') : s;
  }
  const col = c => { let s = ''; while (c > 0) { const m = (c - 1) % 26; s = String.fromCharCode(65 + m) + s; c = Math.floor((c - 1) / 26); } return s; };
  const a1 = (r, c) => col(c) + r;
  const isExname = s => !!s && !NOTE_RE.test(s) && !isLowerCh(s[0]);
  const any = a => a.some(Boolean);
  const startsAny = (s, arr) => arr.some(p => s.startsWith(p));

  function parseGrid(rows) {
    // celdas como en sync.ws_from_grid: texto recortado, los números puros pasan a número
    const G = new Map(), cells = [];
    let maxr = 0;
    rows.forEach((row, i) => (row || []).forEach((v0, j) => {
      let v = String(v0 == null ? '' : v0).trim();
      if (!v) return;
      if (/^-?\d+(\.\d+)?$/.test(v)) v = parseFloat(v);
      const r = i + 1, c = j + 1;
      G.set(r * 100000 + c, v); cells.push([r, c, v]); maxr = Math.max(maxr, r);
    }));
    const g = (r, c) => G.has(r * 100000 + c) ? G.get(r * 100000 + c) : null;
    const gr = (r, c) => raw(g(r, c));
    const headers = [...new Set(cells.filter(([r, c, v]) => isStr(v) && v.toUpperCase().startsWith('MICROCICLO')).map(x => x[0]))].sort((a, b) => a - b);
    let start = null;
    for (const [r, c, v] of cells) {
      if (r <= 2 && isStr(v) && (v.toUpperCase().includes('ENTRENAMIENTO:') || v.toUpperCase().includes('PLANIFICACIÓN:'))) {
        const m = v.match(/(\d{1,2})\/(\d{1,2})\/(\d{2,4})/);
        if (m) { let y = +m[3]; y = y < 100 ? y + 2000 : y; const cand = iso(y, +m[2], +m[1]); if (!start || c > start[0]) start = [c, cand]; }
      }
    }
    start = start ? start[1] : null;
    const dias = [];
    let microsMeta = null;
    headers.forEach((hr, hi) => {
      const mcols = cells.filter(([r, c, v]) => r === hr && isStr(v) && v.toUpperCase().startsWith('MICROCICLO')).map(x => x[1]).sort((a, b) => a - b);
      const firstM = mcols[0];
      const mesocols = cells.filter(([r, c, v]) => r === hr && c < firstM && isStr(v) && v.toUpperCase().includes('MESOCICLO')).map(x => x[1]).sort((a, b) => a - b);
      if (!mesocols.length) return;
      const bc = mesocols[mesocols.length - 1], lc = bc + 1, nc = bc + 2;
      const mesoName = txt(g(hr, bc));
      let drow = null;
      for (let r = hr; r < hr + 4; r++) { const v = g(r, bc); if (isStr(v) && v.toUpperCase().startsWith('DIA')) { drow = r; break; } }
      if (drow == null) return;
      const dname = title(txt(g(drow, bc))).split('Dia').join('Día');
      let pausa = '';
      for (let r = hr; r <= drow; r++) { const v = g(r, bc); if (isStr(v) && v.toUpperCase().includes('PAUSA')) { pausa = v.trim().replace(/^.*PAUSA\s*:?\s*/i, '').split("''").join('"'); break; } }
      const micros = mcols.map((c0, k) => {
        const c1 = k + 1 < mcols.length ? mcols[k + 1] : c0 + 10;
        const lab = txt(g(hr, c0)), m = lab.match(/\((.*?)\)/);
        let fecha = null, nota = '';
        for (let c = c0 + 1; c < Math.min(c1, c0 + 10); c++) {
          const v = g(hr, c);
          if (isStr(v) && /^\d{1,2}\/\d{1,2}\/\d{2,4}\b/.test(v.trim())) {
            const q = v.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})/); const y = +q[3];
            fecha = iso(y < 100 ? y + 2000 : y, +q[2], +q[1]);
          } else if (isStr(v) && v.trim() && v.trim().toUpperCase() !== 'FECHA') nota = v.trim();
        }
        return { c0, tipo: m ? m[1].trim().toLowerCase() : '', fecha, nota };
      });
      if (microsMeta == null || micros.length > microsMeta.length) microsMeta = micros.map(x => ({ tipo: x.tipo }));
      const end = hi + 1 < headers.length ? headers[hi + 1] : drow + 24;
      const rws = []; for (let r = drow + 1; r < end; r++) rws.push(r);
      const ex = [];
      let bloque = '', i = 0;
      const seriesOf = (r, m) => { const v = [], rr = []; for (let s = 0; s < 5; s++) { v.push(numOrText(g(r, m.c0 + 2 * s))); rr.push(numOrText(g(r, m.c0 + 2 * s + 1))); } return [v, rr]; };
      const hasAny = r => micros.some(m => { const [v, rr] = seriesOf(r, m); return any(v) || any(rr); });
      const hasRir = r => micros.some(m => seriesOf(r, m)[1].some(x => x && !x.includes('+')));
      const hasVals = r => micros.some(m => {
        if (any(seriesOf(r, m)[0])) return true;
        for (let s = 0; s < 5; s++) { const x = g(r, m.c0 + 2 * s); if (String(x || '').trim() === '?') return true; }
        return false;
      });
      while (i < rws.length) {
        const r = rws[i];
        const b = txt(g(r, bc));
        if (b.toUpperCase().startsWith('BLOQUE')) bloque = b.replace(/\D/g, '') || b;
        let letter = txt(g(r, lc));
        const name = txt(g(r, nc));
        if (!name && !letter) { i++; continue; }
        if (letter && !/^[A-Ha-h]$/.test(letter)) letter = '';
        if (!name) { i++; continue; }
        if (/^(MESO\s*\d|D[IÍ]A\s*\d|VOLUMEN)/i.test(name)) break;
        const nxt = i + 1 < rws.length ? rws[i + 1] : null;
        const nname = nxt ? txt(g(nxt, nc)) : '', nletter = nxt ? txt(g(nxt, lc)) : '', nb = nxt ? txt(g(nxt, bc)) : '';
        let merge = false;
        if (nxt && !nletter && !startsAny(nb.toUpperCase(), ['BLOQUE', 'MESO'])) {
          if (hasVals(nxt) && (!nname || !isExname(nname))) merge = true;
          else if (hasVals(nxt) && (hasRir(r) || !hasAny(r)) && letter) merge = !isExname(nname) || !hasAny(r);
          else if (!hasVals(nxt) && nname && !isExname(nname)) merge = true;
        }
        const e = { b: bloque, l: letter ? letter.toUpperCase() : '', n: name, nota: '', w: [] };
        if (merge && nname) e.nota = nname;
        for (const m of micros) {
          const [v, rr] = seriesOf(r, m), ss = [];
          if (merge) {
            const [v2, rr2] = seriesOf(nxt, m);
            for (let s = 0; s < 5; s++) {
              const c = m.c0 + 2 * s;
              const kg = any(v2) ? v[s] : '', reps = any(v2) ? v2[s] : v[s];
              let rir = rr[s], pat = rr2[s].includes('+') ? rr2[s] : '';
              if (rir.includes('+')) { pat = rir; rir = ''; }
              let kt = gr(r, c), rt = gr(nxt, c);
              const it = gr(r, c + 1);
              let ck, cr;
              let low = false; for (let q = 0; q < 5; q++) if (gr(nxt, m.c0 + 2 * q)) { low = true; break; }
              if (!any(v2) && !low) { rt = kt; kt = ''; ck = null; cr = a1(r, c); } else { ck = a1(r, c); cr = a1(nxt, c); }
              let xt = ck ? gr(nxt, c + 1) : '';
              if (xt && (xt.includes('+') || xt === it)) xt = '';
              if (kg || reps || rir || kt || rt || it || xt) {
                const d = { kg, r: reps, rir, p: pat, kt, rt, it, ck, cr, ci: a1(r, c + 1) };
                if (xt) d.xt = xt;
                ss.push(d);
              }
            }
          } else {
            for (let s = 0; s < 5; s++) {
              const val = v[s];
              let rir = rr[s], pat = '', kgv = '';
              if (rir.includes('+')) { pat = rir; rir = ''; }
              if (rir) { const t = rir.split(',').join('.').trim(); const f = t === '' ? NaN : Number(t); if (!isNaN(f) && f > 6) { kgv = rir; rir = ''; } }
              const c = m.c0 + 2 * s, rt = gr(r, c), it = gr(r, c + 1);
              if (val || rir || rt || it) ss.push({ kg: kgv, r: val, rir, p: pat, rt, it, cr: a1(r, c), ci: a1(r, c + 1) });
            }
          }
          e.w.push({ f: m.fecha, nota: m.nota, s: ss });
        }
        ex.push(e);
        i += merge ? 2 : 1;
      }
      dias.push({ d: dname, meso: mesoName, pausa, ex });
    });
    // entrada en calor: una columna por día; la activación vigente termina en la primera fila vacía
    const ecs = {};
    const ecCols = cells.filter(([r, c, v]) => r <= 4 && isStr(v) && v.toUpperCase().startsWith('ENTRADA EN CALOR')).map(x => x[1]).sort((a, b) => a - b);
    for (const c of ecCols) {
      const hr0 = Math.min(...cells.filter(([r, cc, v]) => cc === c && isStr(v) && v.toUpperCase().startsWith('ENTRADA EN CALOR')).map(x => x[0]));
      const dn = title(txt(g(hr0 + 1, c))).split('Dia').join('Día');
      const pre = [], secs = [], post = [];
      const stop = headers.length > 1 ? headers[1] + 22 : hr0 + 40;
      let ended = false;
      for (let r = hr0 + 2; r < Math.min(stop, maxr + 1); r++) {
        const a = txt(g(r, c)), t = txt(g(r, c + 1));
        if (!a && !t) { if (secs.length && secs[secs.length - 1].i.length && secs[secs.length - 1].t.toUpperCase().startsWith('ACTIV')) ended = true; continue; }
        if (ended) {
          if (t && (t.includes('Albo Alejandro') || t.includes('Lic.'))) continue;
          if (a.startsWith('*') && !t) { post.push(a.replace(/^[* ]+/, '').trim()); continue; }
          if (t && t.replace(/^\s+/, '').startsWith('-')) { post.push(t.replace(/^[-* ]+/, '').trim()); continue; }
          if (t || /^\d+$/.test(a) || (isUpper(a) && !a.startsWith('-'))) break;
          if (a && a.length > 3) post.push(a.replace(/^[-* ]+/, '').trim());
          continue;
        }
        if (a && !t && a.startsWith('*')) (secs.length ? post : pre).push(a.replace(/^[* ]+/, '').trim());
        else if (a && !t && isUpper(a)) secs.push({ t: capitalize(a), i: [] });
        else if (t && secs.length) { if (t.includes('Albo Alejandro') || t.includes('Lic.')) continue; secs[secs.length - 1].i.push(t); }
        else if (a && !t && secs.length && a.length > 3) post.push(a);
      }
      ecs[dn] = { pre, sec: secs.filter(s => s.i.length), post };
    }
    for (const d of dias) d.ec = Object.prototype.hasOwnProperty.call(ecs, d.d) ? ecs[d.d] : null;
    return { inicio: start, micros: microsMeta || [], dias };
  }
  const slim = o => Array.isArray(o) ? o.map(slim) : (o && typeof o === 'object') ? Object.fromEntries(Object.entries(o).filter(([k, v]) => !(v === '' || v == null || (Array.isArray(v) && !v.length))).map(([k, v]) => [k, slim(v)])) : o;
  /* Igual que sync.build para un alumno */
  function planFromGrid(al) {
    const a = { id: al.id, n: al.n };
    const p = al.grid && al.grid.length ? parseGrid(al.grid) : null;
    if (p && p.dias.length) Object.assign(a, { meso: p.dias[0].meso, inicio: p.inicio, micros: p.micros, dias: p.dias, hoja: al.hoja || '', sync: 1 });
    else Object.assign(a, { meso: '', inicio: null, micros: [], dias: [], prep: 1 });
    return slim(a);
  }
  root.PFParse = { parseGrid, planFromGrid, slim };
})(typeof window !== 'undefined' ? window : globalThis);
