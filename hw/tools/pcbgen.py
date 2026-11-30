"""Small PCB generator on top of KiCad's pcbnew Python API.

Parts are described by pad number -> net name (pad numbers come from the KiCad
footprint; the mapping to datasheet pin names is written next to every part in
gen_*.py).  The same description is used to build the board and to produce a
netlist report + ERC-style checks, so the board can never drift from the
netlist source.
"""
import json
import math
import os
import re

import pcbnew

KICAD_FP = '/usr/share/kicad/footprints'
HERE = os.path.dirname(os.path.abspath(__file__))
CUSTOM_LIB = os.path.normpath(os.path.join(HERE, '..', 'lib', 'custom.pretty'))

NC = None  # explicit "not connected"


def mm(v):
    return pcbnew.FromMM(v)


def V(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def lib_path(lib):
    if lib == 'custom':
        return CUSTOM_LIB
    return os.path.join(KICAD_FP, lib + '.pretty')


class Part:
    def __init__(self, ref, fp, value, pads, lcsc='', side='F', at=None,
                 rot=0, near=None, smt=True, dnp=False, note='', labels=None):
        self.ref, self.fp, self.value, self.pads = ref, fp, value, pads
        self.lcsc, self.side, self.at, self.rot = lcsc, side, at, rot
        self.near, self.smt, self.dnp, self.note = near, smt, dnp, note
        self.labels = labels or {}
        self.obj = None


class Design:
    def __init__(self, name, width, height, corner_r):
        self.name, self.w, self.h, self.r = name, width, height, corner_r
        self.parts = []
        self.holes = []
        self.texts = []
        self.keepouts = []

    # ------------------------------------------------------------------ parts
    def add(self, *a, **k):
        p = Part(*a, **k)
        if any(q.ref == p.ref for q in self.parts):
            raise ValueError('duplicate ref ' + p.ref)
        self.parts.append(p)
        return p

    def R(self, ref, value, n1, n2, size='0603', lcsc='', **k):
        fp = f'Resistor_SMD:R_{size}_{"1608" if size == "0603" else "2012"}Metric'
        return self.add(ref, fp, value, {'1': n1, '2': n2}, lcsc=lcsc, **k)

    def C(self, ref, value, n1, n2, size='0603', lcsc='', **k):
        fp = f'Capacitor_SMD:C_{size}_{"1608" if size == "0603" else "2012"}Metric'
        return self.add(ref, fp, value, {'1': n1, '2': n2}, lcsc=lcsc, **k)

    # ------------------------------------------------------------ net report
    def nets(self):
        nets = {}
        for p in self.parts:
            for pad, n in p.pads.items():
                if n is None:
                    continue
                nets.setdefault(n, []).append((p.ref, pad))
        return nets

    def erc(self, extra_rules=()):
        """Netlist sanity checks. Returns (errors, warnings, report_text)."""
        errs, warns = [], []
        nets = self.nets()
        for n, conns in sorted(nets.items()):
            refs = {r for r, _ in conns}
            if len(conns) < 2:
                errs.append(f'net {n}: only one pin ({conns[0][0]}.{conns[0][1]})')
            elif len(refs) < 2 and n not in ('FS_D', 'OUTB'):
                warns.append(f'net {n}: all pins on one part {refs}')
        for rule in extra_rules:
            e = rule(self, nets)
            errs.extend(e)
        lines = ['ERC report for ' + self.name, '=' * 60,
                 f'parts: {len(self.parts)}   nets: {len(nets)}', '']
        lines.append(f'ERRORS: {len(errs)}')
        lines += ['  ' + e for e in errs]
        lines.append(f'WARNINGS: {len(warns)}')
        lines += ['  ' + w for w in warns]
        lines.append('')
        lines.append('NETLIST')
        for n, conns in sorted(nets.items()):
            lines.append(f'  {n:16s} ' + ' '.join(f'{r}.{p}' for r, p in conns))
        return errs, warns, '\n'.join(lines) + '\n'

    # ------------------------------------------------------------ board build
    def build(self, out_path):
        b = pcbnew.BOARD()
        self.board = b
        ds = b.GetDesignSettings()
        ds.SetCopperLayerCount(2)
        b.SetCopperLayerCount(2)

        netobj = {}
        for n in sorted(self.nets()):
            ni = pcbnew.NETINFO_ITEM(b, n)
            b.Add(ni)
            netobj[n] = ni
        self.netobj = netobj

        self._outline(b)

        for p in self.parts:
            lib, name = p.fp.split(':')
            fp = pcbnew.FootprintLoad(lib_path(lib), name)
            if fp is None:
                raise RuntimeError(f'{p.ref}: footprint {p.fp} not found')
            fp.SetReference(p.ref)
            fp.SetValue(p.value)
            fp.SetFPID(pcbnew.LIB_ID(lib, name))
            props = {'LCSC': p.lcsc}
            if p.note:
                props['Note'] = p.note
            try:
                for k, v in props.items():
                    fp.SetProperty(k, v)
            except AttributeError:
                pass
            named = {pd.GetNumber() for pd in fp.Pads() if pd.GetNumber()}
            missing = named - set(p.pads)
            extra = set(p.pads) - named
            if missing or extra:
                raise RuntimeError(f'{p.ref} {p.fp}: unmapped pads {sorted(missing)} unknown {sorted(extra)}')
            for pd in fp.Pads():
                n = p.pads.get(pd.GetNumber())
                if n is not None:
                    pd.SetNet(netobj[n])
            attrs = fp.GetAttributes()
            if not p.smt:
                attrs |= pcbnew.FP_EXCLUDE_FROM_POS_FILES
            if p.dnp:
                attrs |= pcbnew.FP_EXCLUDE_FROM_BOM
            fp.SetAttributes(attrs)
            for t in (fp.Reference(), fp.Value()):
                if pcbnew.ToMM(t.GetTextSize().x) < 0.8:
                    t.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
                if pcbnew.ToMM(t.GetTextThickness()) < 0.15:
                    t.SetTextThickness(mm(0.15))
            b.Add(fp)
            p.obj = fp
            if p.at is not None:
                self._place(p, *p.at)

        # parts with only a "near" anchor get auto-placed next to it
        for p in self.parts:
            if p.at is None:
                self._autoplace(p)

        for i, (x, y) in enumerate(self.holes):
            fp = pcbnew.FootprintLoad(lib_path('MountingHole'), 'MountingHole_2.2mm_M2')
            fp.SetReference(f'H{i + 1}')
            fp.SetValue('M2')
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM |
                             pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
            fp.Reference().SetVisible(False)
            fp.SetPosition(V(x, y))
            b.Add(fp)

        for (txt, x, y, size, layer, rot) in self.texts:
            t = pcbnew.PCB_TEXT(b)
            t.SetText(txt)
            t.SetPosition(V(x, y))
            t.SetLayer(layer)
            t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
            t.SetTextThickness(mm(max(0.15, size * 0.15)))
            t.SetTextAngleDegrees(rot)
            if layer in (pcbnew.B_SilkS, pcbnew.B_Cu):
                t.SetMirrored(True)
            b.Add(t)

        for (x0, y0, x1, y1, layers) in self.keepouts:
            z = pcbnew.ZONE(b)
            z.SetIsRuleArea(True)
            z.SetDoNotAllowCopperPour(True)
            z.SetDoNotAllowTracks(True)
            z.SetDoNotAllowVias(True)
            z.SetDoNotAllowPads(True)
            z.SetDoNotAllowFootprints(False)
            ls = pcbnew.LSET()
            for l in layers:
                ls.AddLayer(l)
            z.SetLayerSet(ls)
            o = z.Outline()
            o.NewOutline()
            for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                o.Append(mm(x), mm(y))
            z.SetZoneName('ANT_KEEPOUT')
            b.Add(z)

        self._pin_labels(b)
        b.SetFileName(out_path)
        pcbnew.SaveBoard(out_path, b)
        return b

    def _place(self, p, x, y):
        fp = p.obj
        fp.SetPosition(V(x, y))
        if (p.side == 'B') != fp.IsFlipped():
            fp.Flip(V(x, y), False)
        fp.SetOrientationDegrees(p.rot)

    def _outline(self, b):
        w, h, r = self.w, self.h, self.r

        def seg(x0, y0, x1, y1):
            s = pcbnew.PCB_SHAPE(b)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(V(x0, y0))
            s.SetEnd(V(x1, y1))
            s.SetLayer(pcbnew.Edge_Cuts)
            s.SetWidth(mm(0.1))
            b.Add(s)

        def arc(cx, cy, a0):
            s = pcbnew.PCB_SHAPE(b)
            s.SetShape(pcbnew.SHAPE_T_ARC)
            pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
                   for a in (a0, a0 + 45, a0 + 90)]
            s.SetArcGeometry(V(*pts[0]), V(*pts[1]), V(*pts[2]))
            s.SetLayer(pcbnew.Edge_Cuts)
            s.SetWidth(mm(0.1))
            b.Add(s)

        seg(r, 0, w - r, 0)
        seg(w, r, w, h - r)
        seg(w - r, h, r, h)
        seg(0, h - r, 0, r)
        arc(w - r, r, 270)
        arc(w - r, h - r, 0)
        arc(r, h - r, 90)
        arc(r, r, 180)

    # -------------------------------------------------------- auto placement
    def _bbox(self, fp, margin=0.2):
        boxes = [it.GetBoundingBox() for it in fp.GraphicalItems()
                 if it.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd)]
        if not boxes:
            boxes = [fp.GetBoundingBox(False, False)]
        l = min(pcbnew.ToMM(b.GetLeft()) for b in boxes)
        t = min(pcbnew.ToMM(b.GetTop()) for b in boxes)
        r = max(pcbnew.ToMM(b.GetRight()) for b in boxes)
        bt = max(pcbnew.ToMM(b.GetBottom()) for b in boxes)
        return (l - margin, t - margin, r + margin, bt + margin)

    def _occupied(self, side, exclude):
        rects = []
        for q in self.parts:
            if q is exclude or q.obj is None or (q.at is None and not getattr(q, 'placed', False)):
                continue
            th = any(pd.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
                     for pd in q.obj.Pads())
            if q.side == side:
                rects.append(self._bbox(q.obj, 0.0))
            elif th:
                # through-hole pins poke out on the other side
                for pd in q.obj.Pads():
                    if pd.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                        c = pd.GetPosition()
                        s = max(pcbnew.ToMM(pd.GetSize().x), pcbnew.ToMM(pd.GetSize().y)) / 2 + 0.3
                        rects.append((pcbnew.ToMM(c.x) - s, pcbnew.ToMM(c.y) - s,
                                      pcbnew.ToMM(c.x) + s, pcbnew.ToMM(c.y) + s))
        for (x, y) in self.holes:
            rects.append((x - 2.6, y - 2.6, x + 2.6, y + 2.6))
        rects += getattr(self, 'blocked_areas', {}).get(side, [])
        return rects

    def _autoplace(self, p):
        ax, ay = p.near
        occ = self._occupied(p.side, p)
        best = None
        for rot in ((p.rot,) if getattr(p, 'fixed_rot', False) else (p.rot, (p.rot + 90) % 360)):
            for rad in [i * 0.25 for i in range(0, 120)]:
                n = max(1, int(2 * math.pi * rad / 0.5))
                for k in range(n):
                    a = 2 * math.pi * k / n
                    x, y = round(ax + rad * math.cos(a), 2), round(ay + rad * math.sin(a), 2)
                    p.rot = rot
                    self._place(p, x, y)
                    bb = self._bbox(p.obj, 0.0)
                    if bb[0] < 0.6 or bb[1] < 0.6 or bb[2] > self.w - 0.6 or bb[3] > self.h - 0.6:
                        continue
                    if any(not (bb[2] <= r[0] or bb[0] >= r[2] or bb[3] <= r[1] or bb[1] >= r[3]) for r in occ):
                        continue
                    if best is None or rad < best[0]:
                        best = (rad, x, y, rot)
                    break
                if best is not None and best[0] <= rad:
                    break
        if best is None:
            raise RuntimeError(f'cannot place {p.ref} near {p.near}')
        p.rot = best[3]
        self._place(p, best[1], best[2])
        p.placed = True

    # ------------------------------------------------------------ silkscreen
    def _pin_labels(self, b):
        for p in self.parts:
            if not p.labels:
                continue
            fp = p.obj
            layer = pcbnew.B_SilkS if p.side == 'B' else pcbnew.F_SilkS
            dx, dy, size = p.labels.get('_off', (2.0, 0.0, 0.8))
            ang = p.labels.get('_rot', 0)
            for pd in fp.Pads():
                lab = p.labels.get(pd.GetNumber())
                if not lab:
                    continue
                c = pd.GetPosition()
                t = pcbnew.PCB_TEXT(b)
                t.SetText(lab)
                t.SetPosition(pcbnew.VECTOR2I(c.x + mm(dx), c.y + mm(dy)))
                t.SetLayer(layer)
                t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
                t.SetTextThickness(mm(0.15))
                t.SetTextAngleDegrees(ang)
                if layer == pcbnew.B_SilkS:
                    t.SetMirrored(True)
                b.Add(t)


def write_project(path, rules):
    """Minimal KiCad project with JLCPCB-oriented design rules + net classes."""
    tpl = '/usr/share/kicad/template/kicad.kicad_pro'
    with open(tpl) as f:
        pro = json.load(f)
    bd = pro.setdefault('board', {}).setdefault('design_settings', {})
    r = bd.setdefault('rules', {})
    r.update({
        'min_clearance': 0.2, 'min_track_width': 0.2, 'min_via_diameter': 0.6,
        'min_through_hole_diameter': 0.3, 'min_via_annular_width': 0.13,
        'min_hole_clearance': 0.25, 'min_hole_to_hole': 0.5,
        'min_copper_edge_clearance': 0.3, 'min_silk_clearance': 0.0,
        'min_microvia_diameter': 0.2, 'min_microvia_drill': 0.1,
        'allow_blind_buried_vias': False, 'allow_microvias': False,
    })
    sev = bd.setdefault('rule_severities', {})
    # silkscreen cosmetics are reported as warnings, not errors
    for k in ('silk_over_copper', 'silk_overlap', 'silk_edge_clearance', 'text_height',
              'text_thickness', 'lib_footprint_issues', 'lib_footprint_mismatch'):
        sev[k] = 'warning'
    sev['courtyards_overlap'] = 'error'
    ns = pro.setdefault('net_settings', {})
    ns['classes'] = [{
        'name': 'Default', 'clearance': 0.2, 'track_width': 0.2, 'via_diameter': 0.6,
        'via_drill': 0.3, 'microvia_diameter': 0.3, 'microvia_drill': 0.1,
        'diff_pair_width': 0.2, 'diff_pair_gap': 0.2, 'diff_pair_via_gap': 0.25,
        'bus_width': 12, 'line_style': 0, 'pcb_color': 'rgba(0, 0, 0, 0.000)',
        'schematic_color': 'rgba(0, 0, 0, 0.000)', 'wire_width': 6,
    }]
    hv = dict(ns['classes'][0], name='HV', clearance=0.5, track_width=0.4)
    ns['classes'].append(hv)
    ns['netclass_patterns'] = [{'netclass': 'HV', 'pattern': 'COIL_HI'}]
    ns['meta'] = {'version': 3}
    pro['meta']['filename'] = os.path.basename(path)
    with open(path, 'w') as f:
        json.dump(pro, f, indent=2)
    dru = os.path.splitext(path)[0] + '.kicad_dru'
    with open(dru, 'w') as f:
        f.write(rules)
