#!/usr/bin/env python3
"""Runs KiCad's DRC through the pcbnew API (KiCad 7 kicad-cli has no `drc`)
and writes a JSON summary.  usage: drc.py board.kicad_pcb out.json [--refill]"""
import json
import re
import sys
import pcbnew

board_path, out = sys.argv[1], sys.argv[2]
b = pcbnew.LoadBoard(board_path)
if '--refill' in sys.argv:
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
rpt = out.rsplit('.', 1)[0] + '.rpt'
pcbnew.WriteDRCReport(b, rpt, pcbnew.EDA_UNITS_MILLIMETRES, True)
txt = open(rpt).read()
viol, unconn, cur, section = [], [], None, 'viol'
for line in txt.splitlines():
    if line.startswith('** Found') and 'unconnected' in line:
        section = 'unconn'
    m = re.match(r'^\[(\w+)\]: (.*)', line)
    if m:
        cur = {'type': m.group(1), 'description': m.group(2), 'severity': '', 'items': []}
        (unconn if section == 'unconn' else viol).append(cur)
    elif cur is not None:
        m2 = re.search(r'Severity: (\w+)', line)
        if m2:
            cur['severity'] = m2.group(1)
        elif line.strip().startswith('@('):
            cur['items'].append(line.strip())
errors = [v for v in viol if v['severity'] == 'error']
summary = {'board': board_path, 'errors': len(errors),
           'warnings': len(viol) - len(errors), 'unconnected': len(unconn),
           'by_type': {}}
for v in viol:
    k = f"{v['type']} ({v['severity']})"
    summary['by_type'][k] = summary['by_type'].get(k, 0) + 1
json.dump({'summary': summary, 'violations': viol, 'unconnected_items': unconn},
          open(out, 'w'), indent=1)
print(json.dumps(summary, indent=1))
