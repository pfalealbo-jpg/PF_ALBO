# Sincroniza la app con las planillas: pide al Apps Script de Alejandro la hoja vigente de cada alumno
# (valores tal como se ven), arma los planes con parse.py y los cifra en datos.json.
# Cada plan se cifra con una clave que sale del código del alumno (el mismo token que usa para escribir en su planilla).
import json, os, sys, re, csv, base64, hashlib, urllib.request, openpyxl
sys.path.insert(0, os.path.dirname(__file__))
from parse import parse_sheet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def ws_from_grid(grid):
    wb = openpyxl.Workbook(); ws = wb.active
    for i, r in enumerate(grid):
        for j, v in enumerate(r):
            v = str(v).strip()
            if not v: continue
            if re.fullmatch(r'-?\d+(\.\d+)?', v): v = float(v)
            ws.cell(row=i + 1, column=j + 1, value=v)
    return ws

def slim(o):
    if isinstance(o, dict): return {k: slim(v) for k, v in o.items() if v not in ('', None, [])}
    if isinstance(o, list): return [slim(x) for x in o]
    return o

def build(data):
    out = []
    for al in data['alumnos']:
        a = {'id': al['id'], 'n': al['n']}
        p = parse_sheet(ws_from_grid(al['grid'])) if al.get('grid') else None
        if p and p['dias']:
            a.update({'meso': p['dias'][0]['meso'], 'inicio': p['inicio'], 'micros': p['micros'], 'dias': p['dias'], 'hoja': al.get('hoja', ''), 'sync': 1})
        else:
            a.update({'meso': '', 'inicio': None, 'micros': [], 'dias': [], 'prep': 1})
        out.append((al['tok'], slim(a)))
        print(al['n'], '|', al.get('hoja') or '(sin hoja vigente)', '|', a.get('meso', ''), [len(d['ex']) for d in a.get('dias', [])], file=sys.stderr)
    return out

IT = 200000
def encrypt(plans):
    items = []
    b = lambda x: base64.b64encode(x).decode()
    for tok, a in plans:
        salt, iv = os.urandom(16), os.urandom(12)
        key = hashlib.pbkdf2_hmac('sha256', tok.encode(), salt, IT, 32)
        ct = AESGCM(key).encrypt(iv, json.dumps(a, ensure_ascii=False).encode(), None)
        items.append({'n': a['n'], 'k': 2, 's': b(salt), 'iv': b(iv), 'ct': b(ct)})
    items.sort(key=lambda i: i['n'])
    return {'it': IT, 'items': items}

if __name__ == '__main__':
    url, key = os.environ.get('SCRIPT_URL', ''), os.environ.get('SYNC_KEY', '')
    if not url or not key:
        print('Falta el secreto SYNC_KEY: no se actualiza nada todavía'); sys.exit(0)
    with urllib.request.urlopen(url + '?k=' + urllib.parse.quote(key) + '&f=planes', timeout=300) as r:
        data = json.load(r)
    if not data.get('ok'):
        sys.exit('El script respondió: ' + str(data.get('error')))
    plans = build(data)
    h = hashlib.sha256(json.dumps([a for _, a in plans], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    old = open('plan.sha').read().strip() if os.path.exists('plan.sha') else ''
    if h == old:
        print('Sin cambios en las planillas'); sys.exit(0)
    json.dump(encrypt(plans), open('datos.json', 'w'))
    open('plan.sha', 'w').write(h + '\n')
    print('Planes actualizados')
