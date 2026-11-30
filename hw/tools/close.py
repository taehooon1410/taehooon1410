#!/usr/bin/env python3
"""Closing loop for a routed board:
   finish (GND pours + stitching) -> DRC -> give unconnected GND pads a via stub
   and re-route still-open signal nets (router --incremental) -> repeat.
usage: close.py hw/main/main.kicad_pcb hw/main/route.json out/main/drc.json [iterations]"""
import json
import re
import shutil
import subprocess
import sys

pcb, cfgp, drcp = sys.argv[1:4]
iters = int(sys.argv[4]) if len(sys.argv) > 4 else 4
PY = '/usr/bin/python3'
T = 'hw/tools/'


def sh(*a):
    r = subprocess.run([PY, *a], capture_output=True, text=True)
    out = '\n'.join(l for l in (r.stdout + r.stderr).splitlines() if 'memory leak' not in l)
    return r.returncode, out


best = None
for i in range(iters):
    print(f'--- iteration {i + 1}', flush=True)
    print(sh(T + 'finish.py', pcb)[1], flush=True)
    sh(T + 'drc.py', pcb, drcp)
    d = json.load(open(drcp))
    s = d['summary']
    print('errors', s['errors'], 'unconnected', s['unconnected'], flush=True)
    score = s['errors'] * 3 + s['unconnected']
    if best is None or score < best[0]:
        best = (score, i)
        shutil.copy(pcb, pcb + '.best')
    if s['unconnected'] == 0 and s['errors'] == 0:
        break
    gnd, sig = set(), set()
    if s['errors']:
        for v in d['violations']:
            if v['severity'] == 'error':
                print('  ERR', v['type'], v['items'][:2], flush=True)
    for u in d['unconnected_items']:
        for it in u['items']:
            m = re.search(r'Pad (\S+) \[([^\]]+)\] of (\S+)', it)
            if m:
                (gnd if m.group(2) == 'GND' else sig).add((m.group(3), m.group(1), m.group(2)))
            m = re.search(r'Track \[([^\]]+)\]', it)
            if m and m.group(1) != 'GND':  # noqa
                sig.add(('', '', m.group(1)))
    c = json.load(open(cfgp))
    isl = json.load(open(pcb + '.islands.json')) if __import__('os').path.exists(pcb + '.islands.json') else []
    c['fanout_pads'] = sorted({f'{r}.{n}' for r, n, _ in gnd} | set(isl))
    nets = sorted({n for _, _, n in sig})
    c['incremental_order'] = nets + (['GND'] if c['fanout_pads'] else [])
    c['rip_first'] = []
    json.dump(c, open(cfgp, 'w'), indent=1)
    print('re-route:', nets, ' GND stubs:', c['fanout_pads'], flush=True)
    rc, out = sh(T + 'router.py', pcb, cfgp, '--passes', '2', '--incremental')
    print('\n'.join(l for l in out.splitlines() if l.startswith(('pass', 'saved'))), flush=True)

shutil.copy(pcb + '.best', pcb)
print(sh(T + 'finish.py', pcb)[1])
sh(T + 'drc.py', pcb, drcp)
print('final:', json.load(open(drcp))['summary'])
