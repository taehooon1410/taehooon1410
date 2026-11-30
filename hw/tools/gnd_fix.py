#!/usr/bin/env python3
"""Reads drc.json, lists plane-net pads that are not connected to the pour and
writes them into the route config as 'fanout_pads' (router --incremental then
gives just those pads a via stub).   usage: gnd_fix.py drc.json route.json [NET]"""
import json
import re
import sys

drc, cfgp = sys.argv[1], sys.argv[2]
net = sys.argv[3] if len(sys.argv) > 3 else 'GND'
d = json.load(open(drc))
pads = set()
for u in d['unconnected_items']:
    for it in u['items']:
        m = re.search(r'Pad (\S+) \[' + re.escape(net) + r'\] of (\S+)', it)
        if m:
            pads.add(f'{m.group(2)}.{m.group(1)}')
c = json.load(open(cfgp))
c['fanout_pads'] = sorted(pads)
c['incremental_order'] = [net]
json.dump(c, open(cfgp, 'w'), indent=1)
print('unconnected', net, 'pads:', sorted(pads))
