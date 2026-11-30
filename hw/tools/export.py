#!/usr/bin/env python3
"""Fabrication + CAD outputs for one board.

usage: export.py hw/main/main.kicad_pcb out/main
Writes: gerber/ + gerber.zip, bom_jlc.csv, cpl_jlc.csv, <name>.step,
        <name>_autocad.dxf (all layers, one DXF layer each, mm),
        <name>_mech.dxf (outline + holes + courtyards: for the housing),
        dxf/<layer>.dxf, <name>_layers.pdf
"""
import csv
import glob
import json
import os
import shutil
import subprocess
import sys
import zipfile

import ezdxf
from ezdxf.addons import Importer

pcb, out = sys.argv[1], sys.argv[2]
name = os.path.splitext(os.path.basename(pcb))[0]
os.makedirs(out, exist_ok=True)


def run(*a):
    r = subprocess.run(['kicad-cli', 'pcb', 'export', *a], capture_output=True, text=True)
    if r.returncode:
        print(r.stdout, r.stderr)
        raise SystemExit('kicad-cli failed: ' + ' '.join(a))


# ---------------------------------------------------------------- gerbers
gd = os.path.join(out, 'gerber')
shutil.rmtree(gd, ignore_errors=True)
os.makedirs(gd)
run('gerbers', '--layers', 'F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts',
    '--subtract-soldermask', '--no-x2', '-o', gd + '/', pcb)
run('drill', '--format', 'excellon', '--excellon-separate-th', '--generate-map',
    '--map-format', 'gerberx2', '-o', gd + '/', pcb)
with zipfile.ZipFile(os.path.join(out, 'gerber.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir(gd)):
        z.write(os.path.join(gd, f), f)

# ---------------------------------------------------------------- BOM / CPL
parts = json.load(open(os.path.join(os.path.dirname(pcb), 'parts.json')))
pinfo = {p['ref']: p for p in parts}
raw = os.path.join(out, 'cpl_raw.csv')
run('pos', '--format', 'csv', '--units', 'mm', '--side', 'both', '-o', raw, pcb)
rows = list(csv.DictReader(open(raw)))
with open(os.path.join(out, 'cpl_jlc.csv'), 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    for r in rows:
        p = pinfo.get(r['Ref'])
        if not p or not p['smt'] or p['dnp']:
            continue
        w.writerow([r['Ref'], r['PosX'] + 'mm', r['PosY'] + 'mm',
                    'Top' if r['Side'] == 'top' else 'Bottom', r['Rot']])
groups = {}
hand = {}
for p in parts:
    fp = p['fp'].split(':')[1]
    key = (p['value'], fp, p['lcsc'])
    (groups if p['smt'] and not p['dnp'] else hand).setdefault(key, []).append(p['ref'])


def natkey(r):
    import re
    m = re.match(r'([A-Z]+)(\d+)', r)
    return (m.group(1), int(m.group(2))) if m else (r, 0)


for fn, g in (('bom_jlc.csv', groups), ('bom_hand_solder.csv', hand)):
    with open(os.path.join(out, fn), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC', 'Qty'])
        for (val, fp, lcsc), refs in sorted(g.items(), key=lambda kv: natkey(sorted(kv[1], key=natkey)[0])):
            refs = sorted(refs, key=natkey)
            w.writerow([val, ','.join(refs), fp, lcsc, len(refs)])

# ---------------------------------------------------------------- 3D
step = os.path.join(out, name + '.step')
run('step', '--subst-models', '-f', '-o', step, pcb)

# ---------------------------------------------------------------- PDF
run('pdf', '--layers', 'F.Cu,F.Silkscreen,Edge.Cuts', '-o', os.path.join(out, name + '_top.pdf'), pcb)
run('pdf', '--layers', 'B.Cu,B.Silkscreen,Edge.Cuts', '-m', '-o', os.path.join(out, name + '_bottom.pdf'), pcb)

# ---------------------------------------------------------------- DXF (AutoCAD)
LAYERS = [  # kicad layer, dxf layer name, ACI colour
    ('Edge.Cuts', 'OUTLINE', 7), ('F.Cu', 'TOP_COPPER', 1), ('B.Cu', 'BOTTOM_COPPER', 5),
    ('F.Silkscreen', 'TOP_SILK', 2), ('B.Silkscreen', 'BOTTOM_SILK', 6),
    ('F.Mask', 'TOP_MASK', 3), ('B.Mask', 'BOTTOM_MASK', 4),
    ('F.Courtyard', 'TOP_COURTYARD', 8), ('B.Courtyard', 'BOTTOM_COURTYARD', 9),
    ('F.Fab', 'TOP_FAB', 30), ('B.Fab', 'BOTTOM_FAB', 150),
]
dd = os.path.join(out, 'dxf')
shutil.rmtree(dd, ignore_errors=True)
os.makedirs(dd)
for kl, dl, _ in LAYERS:
    run('dxf', '--layers', kl, '--ou', 'mm', '-o', os.path.join(dd, dl + '.dxf'), pcb)
# drill map as DXF (hole circles)
tmpd = os.path.join(dd, '_drill')
os.makedirs(tmpd, exist_ok=True)
run('drill', '--format', 'excellon', '--generate-map', '--map-format', 'dxf', '-o', tmpd + '/', pcb)


def merge(target, layers, extra_drill=True):
    doc = ezdxf.new('R2010', setup=True)
    doc.units = ezdxf.units.MM
    doc.header['$INSUNITS'] = 4
    doc.header['$MEASUREMENT'] = 1
    for kl, dl, col in layers:
        src = ezdxf.readfile(os.path.join(dd, dl + '.dxf'))
        if dl not in doc.layers:
            doc.layers.add(dl, color=col)
        imp = Importer(src, doc)
        ents = list(src.modelspace())
        imp.import_entities(ents, doc.modelspace())
        imp.finalize()
        for e in list(doc.modelspace()):
            if e.dxf.layer not in [x[1] for x in layers] + ['DRILL']:
                e.dxf.layer = dl
                e.dxf.color = 256  # BYLAYER
    if extra_drill:
        # real hole circles (pads + vias), KiCad y-down -> DXF y-up like kicad-cli's DXF
        import pcbnew
        b = pcbnew.LoadBoard(pcb)
        doc.layers.add('DRILL', color=10)
        msp = doc.modelspace()
        for fp in b.GetFootprints():
            for pd in fp.Pads():
                if pd.GetDrillSizeX() > 0:
                    c = pd.GetPosition()
                    r = pcbnew.ToMM(max(pd.GetDrillSizeX(), pd.GetDrillSizeY())) / 2
                    msp.add_circle((pcbnew.ToMM(c.x), -pcbnew.ToMM(c.y)), r, dxfattribs={'layer': 'DRILL'})
        for t in b.GetTracks():
            if t.GetClass() == 'PCB_VIA':
                c = t.GetPosition()
                msp.add_circle((pcbnew.ToMM(c.x), -pcbnew.ToMM(c.y)), pcbnew.ToMM(t.GetDrillValue()) / 2,
                               dxfattribs={'layer': 'DRILL'})
    doc.saveas(target)


merge(os.path.join(out, name + '_autocad.dxf'), LAYERS)
merge(os.path.join(out, name + '_mech.dxf'),
      [l for l in LAYERS if l[1] in ('OUTLINE', 'TOP_COURTYARD', 'BOTTOM_COURTYARD', 'TOP_FAB', 'BOTTOM_FAB')])
shutil.rmtree(tmpd, ignore_errors=True)
print('exported to', out)
for f in sorted(os.listdir(out)):
    print('  ', f)
