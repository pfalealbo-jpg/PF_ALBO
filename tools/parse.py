import re
"""Lee las planillas de personalizados a distancia y arma plan.js para la app y la web."""
import sys, re, json, datetime, openpyxl
from openpyxl.utils import get_column_letter

NOTE_RE = re.compile(r'^(cluster|opcion|opción|realiza|hace|control|colocar|recorda|recordá|\(|-|\*)', re.I)


def txt(v):
    if v is None:
        return ''
    if isinstance(v, datetime.datetime):
        return v
    if isinstance(v, float):
        return ('%g' % v)
    return str(v).strip()


def num_or_text(v):
    """Valor de una celda de series: numero, texto ('42,5', '6+6+6') o fecha mal convertida (RIR '2/3')."""
    if v is None:
        return ''
    if isinstance(v, datetime.datetime):
        return f'{v.day}-{v.month}'
    if isinstance(v, (int, float)):
        return '%g' % v
    s = str(v).strip()
    if s in ('?', '-', 'x', '$', '*$'):
        return ''
    s = s.replace('?', '').strip()
    s = re.sub(r'(?<=\d)\s*((kg|k|R|r)\.?)?(\s*c/\s?[a-zA-Z]+\.?)?$', '', s)
    if len(re.findall(r'[A-Za-zÁÉÍÓÚáéíóúñ]', s)) >= 3:
        return ''
    return s.replace(',', '.') if re.fullmatch(r'\d+[.,]\d+', s) else s


FMT = {}


def raw(v, f=None):
    """Texto de la celda tal cual se ve en la planilla (con el formato de número, ej. '# "k"' -> '50 k')."""
    if v is None:
        return ''
    if isinstance(v, datetime.datetime):
        return f'{v.day}-{v.month}'
    if isinstance(v, (int, float)):
        f = f or 'General'
        suf = ' '.join(re.findall(r'"([^"]*)"', f))
        m = re.search(r'[#0]+(?:[.,]([#0]+))?', f)
        if m and f != 'General':
            dec = m.group(1) or ''
            nz = dec.count('0')
            txt_ = f'{v:.{len(dec)}f}' if dec else f'{round(v):d}'
            if dec and len(dec) > nz:
                txt_ = txt_.rstrip('0') if '.' in txt_ else txt_
                if txt_.endswith('.') and nz == 0: txt_ = txt_[:-1]
        else:
            txt_ = '%g' % v
        txt_ = txt_.replace('.', ',')
        return (txt_ + (' ' + suf if suf else '')).strip()
    return str(v).strip()


def a1(r, c):
    return f'{get_column_letter(c)}{r}'


def is_exname(s):
    return bool(s) and not NOTE_RE.match(s) and not s[0].islower()


def parse_sheet(ws):
    grid = {}
    maxr = 0
    FMT.clear()
    for row in ws.iter_rows():
        for c in row:
            if c.value not in (None, '', ' '):
                grid[(c.row, c.column)] = c.value
                FMT[(c.row, c.column)] = getattr(c, 'number_format', None)
                maxr = max(maxr, c.row)
    g = lambda r, c: grid.get((r, c))
    gr = lambda r, c: raw(grid.get((r, c)), FMT.get((r, c)))
    # bloques de dia: filas con "MICROCICLO"
    headers = sorted({r for (r, c), v in grid.items() if isinstance(v, str) and v.upper().startswith('MICROCICLO')})
    # inicio del meso
    start = None
    for (r, c), v in grid.items():
        if r <= 2 and isinstance(v, str) and ('ENTRENAMIENTO:' in v.upper() or 'PLANIFICACIÓN:' in v.upper()):
            m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{2,4})', v)
            if m:
                y = int(m.group(3)); y = y + 2000 if y < 100 else y
                cand = datetime.date(y, int(m.group(2)), int(m.group(1)))
                if start is None or c > start[0]:
                    start = (c, cand)
    start = start[1] if start else None
    dias = []
    micros_meta = None
    for hi, hr in enumerate(headers):
        mcols = sorted(c for (r, c), v in grid.items() if r == hr and isinstance(v, str) and v.upper().startswith('MICROCICLO'))
        first_m = mcols[0]
        # columna del meso activo: la ultima con MESOCICLO antes de los microciclos
        mesocols = sorted(c for (r, c), v in grid.items() if r == hr and c < first_m and isinstance(v, str) and 'MESOCICLO' in v.upper())
        if not mesocols:
            continue
        bc = mesocols[-1]
        lc, nc = bc + 1, bc + 2
        meso_name = txt(g(hr, bc))
        # fila "DIA n"
        drow = None
        for r in range(hr, hr + 4):
            v = g(r, bc)
            if isinstance(v, str) and v.upper().startswith('DIA'):
                drow = r
                break
        if drow is None:
            continue
        dname = txt(g(drow, bc)).title().replace('Dia', 'Día')
        pausa = ''
        for r in range(hr, drow + 1):
            v = g(r, bc)
            if isinstance(v, str) and 'PAUSA' in v.upper():
                pausa = re.sub(r'^.*PAUSA\s*:?\s*', '', v.strip(), flags=re.I).replace("''", '"')
                break
        micros = []
        for k, c0 in enumerate(mcols):
            c1 = mcols[k + 1] if k + 1 < len(mcols) else c0 + 10
            lab = txt(g(hr, c0))
            m = re.search(r'\((.*?)\)', lab)
            fecha, nota = None, ''
            for c in range(c0 + 1, min(c1, c0 + 10)):
                v = g(hr, c)
                if isinstance(v, datetime.datetime):
                    fecha = v.date().isoformat()
                elif isinstance(v, str) and re.match(r'\d{1,2}/\d{1,2}/\d{2,4}\b', v.strip()):
                    d_, m_, y_ = map(int, re.match(r'(\d{1,2})/(\d{1,2})/(\d{2,4})', v.strip()).groups())
                    fecha = datetime.date(y_ + 2000 if y_ < 100 else y_, m_, d_).isoformat()
                elif isinstance(v, str) and v.strip() and v.strip().upper() != 'FECHA':
                    nota = v.strip()
            micros.append({'c0': c0, 'tipo': (m.group(1).strip().lower() if m else ''), 'fecha': fecha, 'nota': nota})
        if micros_meta is None or len(micros) > len(micros_meta):
            micros_meta = [{'tipo': x['tipo']} for x in micros]
        end = headers[hi + 1] if hi + 1 < len(headers) else drow + 24
        rows = list(range(drow + 1, end))
        # limite: cortar en la primera fila vacia larga
        ex = []
        bloque = ''
        i = 0

        def series_of(r, m):
            vals = [num_or_text(g(r, m['c0'] + 2 * s)) for s in range(5)]
            rirs = [num_or_text(g(r, m['c0'] + 2 * s + 1)) for s in range(5)]
            return vals, rirs

        def has_any(r):
            for m in micros:
                v, rr = series_of(r, m)
                if any(v) or any(rr):
                    return True
            return False

        def has_rir(r):
            for m in micros:
                v, rr = series_of(r, m)
                if any(x and '+' not in x for x in rr):
                    return True
            return False

        def has_vals(r):
            for m in micros:
                v, rr = series_of(r, m)
                if any(v):
                    return True
                # "?" en la columna de reps/kg: lo completa el alumno, tambien cuenta como valor
                if any(str(g(r, m['c0'] + 2 * s) or '').strip() == '?' for s in range(5)):
                    return True
            return False

        while i < len(rows):
            r = rows[i]
            b = txt(g(r, bc))
            if isinstance(b, str) and b.upper().startswith('BLOQUE'):
                bloque = re.sub(r'\D', '', b) or b
            letter = txt(g(r, lc))
            name = txt(g(r, nc))
            if isinstance(name, datetime.datetime):
                name = ''
            if not name and not letter:
                i += 1
                continue
            if letter and not re.fullmatch(r'[A-Ha-h]', str(letter)):
                letter = ''
            if not name:
                i += 1
                continue
            if isinstance(name, str) and re.match(r'^(MESO\s*\d|D[IÍ]A\s*\d|VOLUMEN)', name, re.I):
                break
            nxt = rows[i + 1] if i + 1 < len(rows) else None
            nname = txt(g(nxt, nc)) if nxt else ''
            nletter = txt(g(nxt, lc)) if nxt else ''
            nb = txt(g(nxt, bc)) if nxt else ''
            if isinstance(nname, datetime.datetime):
                nname = ''
            merge = False
            if nxt and not nletter and not (isinstance(nb, str) and nb.upper().startswith(('BLOQUE', 'MESO'))):
                if has_vals(nxt) and (not nname or not is_exname(nname)):
                    merge = True
                elif has_vals(nxt) and (has_rir(r) or not has_any(r)) and letter:
                    # fila de reps con nombre de ejercicio alternativo
                    merge = not is_exname(nname) or not has_any(r)
                elif not has_vals(nxt) and nname and not is_exname(nname):
                    merge = True  # solo nota
            e = {'b': bloque, 'l': str(letter).upper() if letter else '', 'n': name, 'nota': '', 'w': []}
            if merge and nname:
                e['nota'] = nname
            for m in micros:
                v, rr = series_of(r, m)
                ss = []
                if merge:
                    v2, rr2 = series_of(nxt, m)
                    for s in range(5):
                        c = m['c0'] + 2 * s
                        kg, reps, rir = (v[s] if any(v2) else ''), (v2[s] if any(v2) else v[s]), rr[s]
                        pat = rr2[s] if '+' in rr2[s] else ''
                        if '+' in rir:
                            pat, rir = rir, ''
                        kt, rt, it = gr(r, c), gr(nxt, c), gr(r, c + 1)
                        if not any(v2) and not any(gr(nxt, m['c0'] + 2 * q) for q in range(5)):
                            # en este microciclo la fila de abajo esta vacia: la de arriba son las reps
                            kt, rt = '', kt
                            ck = None; cr = a1(r, c)
                        else:
                            ck, cr = a1(r, c), a1(nxt, c)
                        xt = gr(nxt, c + 1) if ck else ''
                        if xt and ('+' in xt or xt == it):
                            xt = ''
                        if kg or reps or rir or kt or rt or it or xt:
                            d_ = {'kg': kg, 'r': reps, 'rir': rir, 'p': pat, 'kt': kt, 'rt': rt, 'it': it, 'ck': ck, 'cr': cr, 'ci': a1(r, c + 1)}
                            if xt:
                                d_['xt'] = xt  # texto en la columna RIR de la fila de reps (p. ej. "8 seg.")
                            ss.append(d_)
                else:
                    for s in range(5):
                        val, rir = v[s], rr[s]
                        pat = ''
                        if '+' in rir:
                            pat, rir = rir, ''
                        kgv = ''
                        try:
                            if rir and float(rir.replace(',', '.')) > 6:
                                kgv, rir = rir, ''
                        except ValueError:
                            pass
                        c = m['c0'] + 2 * s
                        rt, it = gr(r, c), gr(r, c + 1)
                        if val or rir or rt or it:
                            ss.append({'kg': kgv, 'r': val, 'rir': rir, 'p': pat, 'rt': rt, 'it': it, 'cr': a1(r, c), 'ci': a1(r, c + 1)})
                e['w'].append({'f': m['fecha'], 'nota': m['nota'], 's': ss})
            ex.append(e)
            i += 2 if merge else 1
        dias.append({'d': dname, 'meso': meso_name, 'pausa': pausa, 'ex': ex, 'hr': hr, 'drow': drow})
    # entrada en calor
    ecs = {}
    ec_cols = sorted(c for (r, c), v in grid.items() if r <= 4 and isinstance(v, str) and v.upper().startswith('ENTRADA EN CALOR'))
    for c in ec_cols:
        hr0 = min(r for (r, cc), v in grid.items() if cc == c and isinstance(v, str) and v.upper().startswith('ENTRADA EN CALOR'))
        dn = txt(g(hr0 + 1, c)).title().replace('Dia', 'Día')
        pre, secs, post = [], [], []
        stop = headers[1] + 22 if len(headers) > 1 else hr0 + 40
        ended = False
        for r in range(hr0 + 2, min(stop, maxr + 1)):
            a, t = txt(g(r, c)), txt(g(r, c + 1))
            if isinstance(a, datetime.datetime): a = ''
            if isinstance(t, datetime.datetime): t = ''
            # la activacion vigente termina en la primera fila vacia; lo de abajo son activaciones viejas
            if not a and not t:
                if secs and secs[-1]['i'] and secs[-1]['t'].upper().startswith('ACTIV'):
                    ended = True
                continue
            if ended:
                if t and ('Albo Alejandro' in t or 'Lic.' in t):
                    continue
                if a.startswith('*') and not t:
                    post.append(a.lstrip('* ').strip()); continue
                if t and t.lstrip().startswith('-'):
                    post.append(t.lstrip('-* ').strip()); continue
                if t or re.match(r'^\d+$', a) or a.isupper() and not a.startswith('-'):
                    break
                if a and len(a) > 3:
                    post.append(a.lstrip('-* ').strip())
                continue
            if a and not t and a.startswith('*'):
                (post if secs else pre).append(a.lstrip('* ').strip())
            elif a and not t and a.isupper():
                secs.append({'t': a.capitalize(), 'i': []})
            elif t and secs:
                if 'Albo Alejandro' in t or 'Lic.' in t:
                    continue
                secs[-1]['i'].append(t)
            elif a and not t and secs and len(a) > 3:
                post.append(a)
        ecs[dn] = {'pre': pre, 'sec': [s for s in secs if s['i']], 'post': post}
    # fin de la entrada en calor general ("* AL FINALIZAR...")
    for d in dias:
        d['ec'] = ecs.get(d['d'])
        del d['hr'], d['drow']
    return {'inicio': start.isoformat() if start else None, 'micros': micros_meta or [], 'dias': dias}


def parse_circuit(ws):
    grid = {}
    for row in ws.iter_rows():
        for c in row:
            if c.value not in (None, '', ' '):
                grid[(c.row, c.column)] = c.value
    g = lambda r, c: grid.get((r, c))
    hr = min(r for (r, c), v in grid.items() if isinstance(v, str) and v.upper().startswith('MICROCICLO'))
    mcols = sorted(c for (r, c), v in grid.items() if r == hr and isinstance(v, str) and v.upper().startswith('MICROCICLO'))
    micros = [{'c0': c, 'tipo': (re.search(r'\((.*?)\)', g(hr, c)) or [None, ''])[1]} for c in mcols]
    fmt = lambda v: (v.strftime('%M:%S').lstrip('0').lstrip(':') if isinstance(v, (datetime.time, datetime.datetime)) else num_or_text(v))
    blocks, cur = [], None
    for r in range(hr + 2, hr + 40):
        b, l, n, mat = txt(g(r, 2)), txt(g(r, 3)), txt(g(r, 4)), txt(g(r, 5))
        if isinstance(b, str) and b.upper().startswith('BLOQUE'):
            cur = {'b': re.sub(r'\D', '', b), 'ex': [], 'w': []}
            blocks.append(cur)
            for m in micros:
                c = m['c0']
                cur['w'].append({'reps': fmt(g(r, c)), 'trab': fmt(g(r, c + 2)), 'micro': fmt(g(r, c + 4)), 'series': fmt(g(r, c + 6)), 'macro': fmt(g(r, c + 8))})
        if cur is not None and n and isinstance(n, str):
            cur['ex'].append({'l': str(l), 'n': n, 'mat': mat if isinstance(mat, str) and mat != '-' else ''})
    ini = None
    v = g(1, 2)
    if isinstance(v, str):
        m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{2,4})', v)
        if m:
            y = int(m.group(3)); y = y + 2000 if y < 100 else y
            ini = datetime.date(y, int(m.group(2)), int(m.group(1))).isoformat()
    return {'inicio': ini, 'micros': [{'tipo': m['tipo']} for m in micros], 'bloques': blocks}


if __name__ == '__main__':
    path, sheet = sys.argv[1], sys.argv[2]
    wb = openpyxl.load_workbook(path, data_only=True)
    out = parse_circuit(wb[sheet]) if 'CIRCUITO' in sheet.upper() else parse_sheet(wb[sheet])
    print(json.dumps(out, ensure_ascii=False, indent=1))
