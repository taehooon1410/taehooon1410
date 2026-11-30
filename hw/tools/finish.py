#!/usr/bin/env python3
"""Adds GND pours on both layers, stitching vias on a 5 mm grid, fills zones.
usage: finish.py board.kicad_pcb [--pitch 5]"""
import math
import sys

import pcbnew

F = pcbnew.FromMM
path = sys.argv[1]
pitch = float(sys.argv[sys.argv.index('--pitch') + 1]) if '--pitch' in sys.argv else 5.0
b = pcbnew.LoadBoard(path)
gnd = b.FindNet('GND')

# remove previous pours / stitching vias (idempotent re-runs)
_tracks = list(b.GetTracks())   # before zone removal (pcbnew 7 python quirk)
_zones = [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetNetname() == 'GND']
for t in _tracks:
    if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND' and t.IsLocked():
        b.Remove(t)
for z in _zones:
    b.Remove(z)

bb = b.GetBoardEdgesBoundingBox()
x0, y0, x1, y1 = bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()


def add_zone(layer):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    z.SetNet(gnd)
    o = z.Outline()
    o.NewOutline()
    for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        o.Append(x, y)
    z.SetLocalClearance(F(0.25))
    z.SetMinThickness(F(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetThermalReliefGap(F(0.3))
    z.SetThermalReliefSpokeWidth(F(0.4))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetZoneName('GND_' + ('F' if layer == pcbnew.F_Cu else 'B'))
    b.Add(z)
    return z


zf = add_zone(pcbnew.F_Cu)
zb = add_zone(pcbnew.B_Cu)
filler = pcbnew.ZONE_FILLER(b)
filler.Fill(b.Zones())

# drilled holes (for hole-to-hole spacing)
holes = []
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.GetDrillSizeX() > 0:
            holes.append((p.GetPosition(), max(p.GetDrillSizeX(), p.GetDrillSizeY()) / 2))
for t in b.GetTracks():
    if t.GetClass() == 'PCB_VIA':
        holes.append((t.GetPosition(), t.GetDrillValue() / 2))

keep = [z.Outline() for z in b.Zones() if z.GetIsRuleArea()]
fz = zf.GetFilledPolysList(pcbnew.F_Cu)
bz = zb.GetFilledPolysList(pcbnew.B_Cu)
R = F(0.3 + 0.08)   # via ring + margin must lie fully inside both fills
added = 0
y = y0 + F(pitch / 2)
while y < y1:
    x = x0 + F(pitch / 2)
    while x < x1:
        c = pcbnew.VECTOR2I(int(x), int(y))
        pts = [c] + [pcbnew.VECTOR2I(int(x + R * math.cos(a)), int(y + R * math.sin(a)))
                     for a in [i * math.pi / 4 for i in range(8)]]
        ok = all(fz.Contains(p) and bz.Contains(p) for p in pts)
        ok = ok and not any(k.Contains(c) for k in keep)
        if ok:
            for (hp, hr) in holes:
                if math.hypot(hp.x - c.x, hp.y - c.y) < hr + F(0.15 + 0.55):
                    ok = False
                    break
        if ok:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(c)
            v.SetWidth(F(0.6))
            v.SetDrill(F(0.3))
            v.SetViaType(pcbnew.VIATYPE_THROUGH)
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetNet(gnd)
            v.SetLocked(True)      # marks it as a stitching via
            b.Add(v)
            holes.append((c, F(0.15)))
            added += 1
        x += F(pitch)
    y += F(pitch)

filler.Fill(b.Zones())


def add_via(c):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(c)
    v.SetWidth(F(0.6))
    v.SetDrill(F(0.3))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(gnd)
    v.SetLocked(True)
    b.Add(v)
    holes.append((c, F(0.15)))


def via_ok(c, fz, bz):
    pts = [c] + [pcbnew.VECTOR2I(int(c.x + R * math.cos(a)), int(c.y + R * math.sin(a)))
                 for a in [i * math.pi / 4 for i in range(8)]]
    if not all(fz.Contains(p) and bz.Contains(p) for p in pts):
        return False
    if any(k.Contains(c) for k in keep):
        return False
    return all(math.hypot(hp.x - c.x, hp.y - c.y) >= hr + F(0.15 + 0.55) for (hp, hr) in holes)


# plane connectivity: fragments of both pours are nodes, GND vias / THT pads join
# an F fragment with the B fragment under it.  Every group of fragments that is
# not joined to the main (largest) group gets a via where one of its fragments
# overlaps a main-group fragment on the other layer.
def fragments():
    out = []
    for li, z in ((0, zf), (1, zb)):
        ps = z.GetFilledPolysList(pcbnew.F_Cu if li == 0 else pcbnew.B_Cu)
        for oi in range(ps.OutlineCount()):
            sub = pcbnew.SHAPE_POLY_SET()
            sub.AddOutline(ps.Outline(oi))
            for hi in range(ps.HoleCount(oi)):
                sub.AddHole(ps.CHole(oi, hi), 0)
            out.append((li, sub, abs(sub.Area())))
    return out


def groups(frs):
    parent = list(range(len(frs)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    joins = [t.GetPosition() for t in b.GetTracks()
             if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND']
    joins += [p.GetPosition() for fp in b.GetFootprints() for p in fp.Pads()
              if p.GetNetname() == 'GND' and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    for c in joins:
        hit = [i for i, (li, sub, _) in enumerate(frs) if sub.Collide(c, F(0.05))]
        for i in hit[1:]:
            parent[find(i)] = find(hit[0])
    return [find(i) for i in range(len(frs))]


for it in range(4):
    frs = fragments()
    g = groups(frs)
    area = {}
    for i, (li, sub, a) in enumerate(frs):
        area[g[i]] = area.get(g[i], 0) + a
    main = max(area, key=area.get)
    fz = zf.GetFilledPolysList(pcbnew.F_Cu)
    bz = zb.GetFilledPolysList(pcbnew.B_Cu)
    new = 0
    done_groups = set()
    for i, (li, sub, a) in enumerate(frs):
        if g[i] == main or g[i] in done_groups:
            continue
        others = [sub2 for j, (lj, sub2, _) in enumerate(frs) if lj != li and g[j] == main]
        bbx = sub.BBox()
        step = F(0.3)
        yy = bbx.GetTop()
        placed = False
        while yy <= bbx.GetBottom() and not placed:
            xx = bbx.GetLeft()
            while xx <= bbx.GetRight():
                c = pcbnew.VECTOR2I(int(xx), int(yy))
                if sub.Contains(c) and any(o.Contains(c) for o in others) and via_ok(c, fz, bz):
                    add_via(c)
                    new += 1
                    placed = True
                    done_groups.add(g[i])
                    break
                xx += step
            yy += step
    print(f'plane groups: {len(set(g))}, bridging vias added: {new}')
    if not new:
        break
    filler.Fill(b.Zones())

# report GND SMD pads sitting in islands that still have no via (the closing
# loop gives those pads a routed stub to a via)
import json
fz = zf.GetFilledPolysList(pcbnew.F_Cu)
bz = zb.GetFilledPolysList(pcbnew.B_Cu)
gvias = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == 'PCB_VIA' and t.GetNetname() == 'GND']
tht = [p.GetPosition() for fp in b.GetFootprints() for p in fp.Pads()
       if p.GetNetname() == 'GND' and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
lonely = []
for layer, ps in ((pcbnew.F_Cu, fz), (pcbnew.B_Cu, bz)):
    for oi in range(ps.OutlineCount()):
        sub = pcbnew.SHAPE_POLY_SET()
        sub.AddOutline(ps.Outline(oi))
        if any(sub.Contains(v) for v in gvias + tht):
            continue
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.GetNetname() == 'GND' and p.IsOnLayer(layer) and \
                        p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and sub.Collide(p.GetPosition(), F(0.6)):
                    lonely.append(f'{fp.GetReference()}.{p.GetNumber()}')
json.dump(sorted(set(lonely)), open(path + '.islands.json', 'w'))
print('GND pads in via-less islands:', sorted(set(lonely)))
pcbnew.SaveBoard(path, b)
print('stitching vias added:', added)
