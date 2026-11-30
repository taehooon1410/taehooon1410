#!/usr/bin/env python3
"""Grid-based 2-layer autorouter for KiCad boards (pcbnew API + numba A*).

Written because Freerouting could not be downloaded in the build container.
  * 0.05 mm grid, 8-direction moves (0/45/90 deg), through vias
  * clearances are checked with exact Euclidean distance transforms of the
    rasterised copper, so DRC-clean results at 0.2/0.2 mm are the norm
  * per-net track widths with automatic neck-down when a connection does not
    fit at full width, per-net clearance overrides (e.g. COIL_HI 0.5 mm)
  * multi-pin nets are grown as Steiner-ish trees (nearest pad first)
  * rip-up: failed nets are moved to the front and the board is re-routed

usage: router.py board.kicad_pcb config.json [--passes N]
config.json: {"widths": {net: mm}, "clearance": {net: mm}, "order": [net,...],
              "skip": [net,...], "default_width": 0.2}
Existing tracks/vias on the board are kept and treated as pre-routed.
"""
import json
import math
import sys
import time

import numpy as np
from numba import njit
from PIL import Image, ImageDraw
from scipy import ndimage

import pcbnew

G = 0.05            # grid pitch (mm)
CLR = 0.2           # default clearance
EDGE_CLR = 0.4      # copper-to-edge (rule 0.3 + raster margin)
HOLE_CLR = 0.25     # copper to non-plated holes (JLC hole clearance)
VIA_D, VIA_DRILL = 0.6, 0.3
HOLE2HOLE = 0.5
MARGIN = 0.5 * G    # rasterisation safety margin (unbiased raster, DRC verifies)
VIA_COST = 24.0     # in grid steps (= 1.2 mm of track)
OBST = -1           # non-plated holes
NOCONN = -2         # copper pads without a net (normal clearance)


def tomm(v):
    return pcbnew.ToMM(v)


# ------------------------------------------------------------------ A* core
@njit(cache=True)
def astar(free, via_ok, src, tgt, tbox, via_cost, hw, gscore, came, pen, dcost):
    """free: (2,H,W) bool, via_ok: (H,W) bool, src: (N,3) int (l,y,x),
    tgt: (2,H,W) bool, tbox: (x0,y0,x1,y1).  Returns path as (M,3) array."""
    L, H, W = free.shape
    HWs = H * W
    gscore[:] = np.inf
    came[:] = -1
    heap_f = np.empty(12_000_000, np.float32)
    heap_s = np.empty(12_000_000, np.int32)
    n = 0

    def h(y, x):
        dx = 0
        if x < tbox[0]:
            dx = tbox[0] - x
        elif x > tbox[2]:
            dx = x - tbox[2]
        dy = 0
        if y < tbox[1]:
            dy = tbox[1] - y
        elif y > tbox[3]:
            dy = y - tbox[3]
        mn = min(dx, dy)
        mx = max(dx, dy)
        return (mx - mn) + 1.41421356 * mn

    for i in range(src.shape[0]):
        l, y, x = src[i, 0], src[i, 1], src[i, 2]
        s = l * HWs + y * W + x
        if gscore[s] == 0.0:
            continue
        gscore[s] = 0.0
        # push
        f = hw * h(y, x)
        j = n
        n += 1
        heap_f[j] = f
        heap_s[j] = s
        while j > 0:
            p = (j - 1) // 2
            if heap_f[p] <= heap_f[j]:
                break
            heap_f[p], heap_f[j] = heap_f[j], heap_f[p]
            heap_s[p], heap_s[j] = heap_s[j], heap_s[p]
            j = p

    DX = np.array([1, -1, 0, 0, 1, 1, -1, -1])
    DY = np.array([0, 0, 1, -1, 1, -1, 1, -1])
    DC = np.array([1.0, 1.0, 1.0, 1.0, 1.41421356, 1.41421356, 1.41421356, 1.41421356])
    goal = -1
    expanded = 0
    while n > 0:
        f = heap_f[0]
        s = heap_s[0]
        n -= 1
        if n > 0:
            heap_f[0] = heap_f[n]
            heap_s[0] = heap_s[n]
            j = 0
            while True:
                a = 2 * j + 1
                b = a + 1
                m = j
                if a < n and heap_f[a] < heap_f[m]:
                    m = a
                if b < n and heap_f[b] < heap_f[m]:
                    m = b
                if m == j:
                    break
                heap_f[m], heap_f[j] = heap_f[j], heap_f[m]
                heap_s[m], heap_s[j] = heap_s[j], heap_s[m]
                j = m
        l = s // HWs
        r = s - l * HWs
        y = r // W
        x = r - y * W
        gs = gscore[s]
        if f - hw * h(y, x) > gs + 1e-3:
            continue  # stale
        if tgt[l, y, x]:
            goal = s
            break
        expanded += 1
        if expanded > 8_000_000:
            break
        # neighbours
        for k in range(9):
            if k < 8:
                nx = x + DX[k]
                ny = y + DY[k]
                if nx < 0 or ny < 0 or nx >= W or ny >= H:
                    continue
                nl = l
                if not free[nl, ny, nx]:
                    continue
                if k >= 4:
                    # no corner cutting on diagonals
                    if not free[l, y, nx] or not free[l, ny, x]:
                        continue
                c = DC[k] * dcost[l, k]
            else:
                if not via_ok[y, x]:
                    continue
                nl = 1 - l
                nx = x
                ny = y
                if not free[nl, ny, nx]:
                    continue
                c = via_cost
            ns = nl * HWs + ny * W + nx
            ng = gs + c + pen[nl, ny, nx]
            if ng < gscore[ns]:
                gscore[ns] = ng
                came[ns] = s
                if n >= heap_f.shape[0]:
                    return np.zeros((0, 3), np.int64)
                j = n
                n += 1
                heap_f[j] = ng + hw * h(ny, nx)
                heap_s[j] = ns
                while j > 0:
                    p = (j - 1) // 2
                    if heap_f[p] <= heap_f[j]:
                        break
                    heap_f[p], heap_f[j] = heap_f[j], heap_f[p]
                    heap_s[p], heap_s[j] = heap_s[j], heap_s[p]
                    j = p
    if goal < 0:
        return np.zeros((0, 3), np.int64)
    cnt = 0
    s = goal
    while s >= 0:
        cnt += 1
        s = came[s]
    out = np.empty((cnt, 3), np.int64)
    s = goal
    i = cnt - 1
    while s >= 0:
        l = s // HWs
        r = s - l * HWs
        out[i, 0] = l
        out[i, 1] = r // W
        out[i, 2] = r - (r // W) * W
        i -= 1
        s = came[s]
    return out


# ------------------------------------------------------------- the router
class Router:
    def __init__(self, board, cfg):
        self.b = board
        self.cfg = cfg
        bb = board.GetBoardEdgesBoundingBox()
        self.x0, self.y0 = tomm(bb.GetLeft()) - 0.5, tomm(bb.GetTop()) - 0.5
        self.W = int(math.ceil((tomm(bb.GetWidth()) + 1.0) / G)) + 1
        self.H = int(math.ceil((tomm(bb.GetHeight()) + 1.0) / G)) + 1
        self.netname = {}
        self.netcode = {}
        for code, ni in board.GetNetsByNetcode().items():
            self.netname[code] = ni.GetNetname()
            self.netcode[ni.GetNetname()] = code
        self._raster_static()

    # mm <-> grid
    def g(self, x, y):
        return (x - self.x0) / G, (y - self.y0) / G

    def mmxy(self, gx, gy):
        return self.x0 + gx * G, self.y0 + gy * G

    def _hole_pts(self, ps):
        out = []
        for oi in range(ps.OutlineCount()):
            for hi in range(ps.HoleCount(oi)):
                h = ps.CHole(oi, hi)
                out.append([tuple(v + 0.5 for v in self.g(tomm(h.CPoint(i).x), tomm(h.CPoint(i).y)))
                            for i in range(h.PointCount())])
        return out

    def _poly_pts(self, ps):
        pts = []
        for oi in range(ps.OutlineCount()):
            ol = ps.Outline(oi)
            # +0.5 px: PIL fills pixels [floor(x0), floor(x1)]; the offset turns that
            # into rounding, i.e. an unbiased raster (error <= half a cell)
            pts.append([tuple(v + 0.5 for v in self.g(tomm(ol.CPoint(i).x), tomm(ol.CPoint(i).y)))
                        for i in range(ol.PointCount())])
        return pts

    def _raster_static(self):
        H, W = self.H, self.W
        imgs = [Image.new('I', (W, H), 0), Image.new('I', (W, H), 0)]
        drs = [ImageDraw.Draw(i) for i in imgs]
        hole_img = Image.new('L', (W, H), 0)
        hd = ImageDraw.Draw(hole_img)
        self.pads = {}  # netcode -> list of pad dicts
        draw_later = []
        BIG = 10 ** 6
        BIG2 = 10 ** 6 + 1
        for fp in self.b.GetFootprints():
            for pad in fp.Pads():
                code = pad.GetNetCode()
                val = code if code > 0 else BIG2
                attr = pad.GetAttribute()
                layers = []
                if pad.IsOnLayer(pcbnew.F_Cu):
                    layers.append(0)
                if pad.IsOnLayer(pcbnew.B_Cu):
                    layers.append(1)
                cells = []
                for l in layers:
                    ps = pcbnew.SHAPE_POLY_SET()
                    pad.TransformShapeToPolygon(ps, pcbnew.F_Cu if l == 0 else pcbnew.B_Cu,
                                                0, pcbnew.FromMM(0.005))
                    holes_ = self._hole_pts(ps)
                    draw_later.append((0 if holes_ else 1, l, val, self._poly_pts(ps), holes_))
                    cells.append((l, ps))
                if attr in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) and pad.GetDrillSizeX() > 0:
                    c = pad.GetPosition()
                    cx, cy = self.g(tomm(c.x), tomm(c.y))
                    cx, cy = cx + 0.5, cy + 0.5
                    r = tomm(max(pad.GetDrillSizeX(), pad.GetDrillSizeY())) / 2 / G
                    hd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1)
                    if attr == pcbnew.PAD_ATTRIB_NPTH:
                        for l in (0, 1):
                            drs[l].ellipse([cx - r, cy - r, cx + r, cy + r], fill=BIG)
                if code > 0:
                    c = pad.GetPosition()
                    self.pads.setdefault(code, []).append({
                        'ref': fp.GetReference(), 'num': pad.GetNumber(),
                        'layers': layers, 'polys': cells,
                        'center': self.g(tomm(c.x), tomm(c.y))})
        # pads with holes (rings) first, so pads inside a ring are not erased
        for (_, l, val, outl, holes_) in sorted(draw_later, key=lambda t: t[0]):
            for pts in outl:
                if len(pts) >= 3:
                    drs[l].polygon(pts, fill=val)
            for pts in holes_:
                if len(pts) >= 3:
                    drs[l].polygon(pts, fill=0)
        cop = np.stack([np.array(i, dtype=np.int64) for i in imgs])
        cop[cop == BIG] = OBST
        cop[cop == BIG2] = NOCONN
        self.cop = cop.astype(np.int32)
        self.padcop = self.cop.copy()           # pads only (for via-in-pad check)
        self.holes = np.array(hole_img, dtype=bool)
        # per-pad cell masks
        for code, plist in self.pads.items():
            for p in plist:
                m = np.zeros((2, H, W), bool)
                for (l, ps) in p['polys']:
                    im = Image.new('L', (W, H), 0)
                    d = ImageDraw.Draw(im)
                    for pts in self._poly_pts(ps):
                        if len(pts) >= 3:
                            d.polygon(pts, fill=1)
                    for pts in self._hole_pts(ps):
                        if len(pts) >= 3:
                            d.polygon(pts, fill=0)
                    m[l] = np.array(im, dtype=bool)
                ys, xs = np.nonzero(m[0] | m[1])
                if len(ys) == 0:
                    cx, cy = p['center']
                    for l in p['layers']:
                        m[l, int(round(cy)), int(round(cx))] = True
                p['mask'] = m
        # board inside
        ps = pcbnew.SHAPE_POLY_SET()
        self.b.GetBoardPolygonOutlines(ps)
        im = Image.new('L', (W, H), 0)
        d = ImageDraw.Draw(im)
        for pts in self._poly_pts(ps):
            d.polygon(pts, fill=1)
        self.inside = np.array(im, dtype=bool)
        self.dist_edge = ndimage.distance_transform_edt(self.inside) * G
        # keep-out rule areas
        self.keep = np.zeros((2, H, W), bool)
        for z in self.b.Zones():
            if not z.GetIsRuleArea() or not z.GetDoNotAllowTracks():
                continue
            im = Image.new('L', (W, H), 0)
            d = ImageDraw.Draw(im)
            for pts in self._poly_pts(z.Outline()):
                d.polygon(pts, fill=1)
            m = np.array(im, dtype=bool)
            for l, lay in ((0, pcbnew.F_Cu), (1, pcbnew.B_Cu)):
                if z.IsOnLayer(lay):
                    self.keep[l] |= m
        self.gscore = np.empty(2 * H * W, np.float64)
        self.came = np.empty(2 * H * W, np.int64)
        self.zpen = np.zeros((2, H, W), np.float32)
        # direction cost per layer: k = 0,1 horizontal, 2,3 vertical, 4..7 diagonal
        # front prefers horizontal, back prefers vertical (keeps routing channels open)
        nh = self.cfg.get('off_dir_cost', 1.5)
        self.dcost = np.array([[1, 1, nh, nh, 1.15, 1.15, 1.15, 1.15],
                               [nh, nh, 1, 1, 1.15, 1.15, 1.15, 1.15]], np.float64)
        self.static_holes = self.holes.copy()
        self.vias = {}
        self.results, self.fails, self.ripcount, self.requeue = {}, {}, {}, []
        self.incremental = False

    # ------------------------------------------------------------ helpers
    def clr(self, code):
        return self.cfg.get('clearance', {}).get(self.netname.get(code, ''), CLR)

    def free_maps(self, code, w, base=None):
        """track-centre-allowed map for net `code` with width w (both layers).
        base: copper raster to test against (default: current copper incl. tracks)."""
        cop = self.cop if base is None else base
        hi = {self.netcode[n]: c for n, c in self.cfg.get('clearance', {}).items()
              if n in self.netcode}
        myc = self.clr(code)
        free = np.empty((2, self.H, self.W), bool)
        for l in (0, 1):
            c = cop[l]
            foreign = (c != 0) & (c != code) & (c != OBST)
            ok = ndimage.distance_transform_edt(~foreign) * G >= w / 2 + myc + MARGIN
            obst = c == OBST
            if obst.any():
                ok &= ndimage.distance_transform_edt(~obst) * G >= w / 2 + HOLE_CLR + MARGIN
            for hc, hcl in hi.items():
                if hc == code or hcl <= myc:
                    continue
                m = c == hc
                if m.any():
                    ok &= ndimage.distance_transform_edt(~m) * G >= w / 2 + hcl + MARGIN
            ok &= self.dist_edge >= w / 2 + EDGE_CLR + MARGIN
            ok &= ~self.keep[l]
            free[l] = ok
        return free

    def via_map(self, code, base=None, holes=None):
        cop = self.cop if base is None else base
        hol = self.holes if holes is None else holes
        r = VIA_D / 2
        ok = self.dist_edge >= r + EDGE_CLR + MARGIN
        myc = self.clr(code)
        for l in (0, 1):
            c = cop[l]
            foreign = ((c != 0) & (c != code)) | (self.padcop[l] != 0)
            ok &= ndimage.distance_transform_edt(~foreign) * G >= r + max(myc, HOLE_CLR) + MARGIN
            for n, hcl in self.cfg.get('clearance', {}).items():
                hc = self.netcode.get(n)
                if hc is None or hc == code or hcl <= max(myc, HOLE_CLR):
                    continue
                m = c == hc
                if m.any():
                    ok &= ndimage.distance_transform_edt(~m) * G >= r + hcl + MARGIN
            ok &= ~self.keep[l]
        if hol.any():
            ok &= ndimage.distance_transform_edt(~hol) * G >= VIA_DRILL / 2 + HOLE2HOLE + MARGIN
        return ok

    def paint_track(self, code, a, b, w, l):
        """rasterise segment a-b (grid coords) of width w on layer l."""
        (ax, ay), (bx, by) = a, b
        rad = w / 2 / G
        x0 = int(max(0, math.floor(min(ax, bx) - rad - 1)))
        x1 = int(min(self.W - 1, math.ceil(max(ax, bx) + rad + 1)))
        y0 = int(max(0, math.floor(min(ay, by) - rad - 1)))
        y1 = int(min(self.H - 1, math.ceil(max(ay, by) + rad + 1)))
        ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1]
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        if L2 == 0:
            t = np.zeros_like(xs, dtype=float)
        else:
            t = np.clip(((xs - ax) * dx + (ys - ay) * dy) / L2, 0, 1)
        d = np.hypot(xs - (ax + t * dx), ys - (ay + t * dy))
        m = d <= rad + 1e-6
        sub = self.cop[l, y0:y1 + 1, x0:x1 + 1]
        sub[m & (sub == 0)] = code

    def paint_via(self, code, x, y):
        self.vias.setdefault(code, []).append((x, y))
        for l in (0, 1):
            self.paint_track(code, (x, y), (x, y), VIA_D, l)
        self._hole(self.holes, x, y)

    def _hole(self, arr, x, y):
        r = VIA_DRILL / 2 / G
        ys, xs = np.mgrid[max(0, int(y - r - 1)):int(y + r + 2), max(0, int(x - r - 1)):int(x + r + 2)]
        m = np.hypot(xs - x, ys - y) <= r
        arr[ys[m], xs[m]] = True

    def rip(self, vcode):
        """remove all tracks/vias of net vcode (pads stay)."""
        name = self.netname[vcode]
        self.cop[(self.cop == vcode) & (self.padcop != vcode)] = 0
        self.vias.pop(vcode, None)
        self.holes = self.static_holes.copy()
        for vl in self.vias.values():
            for (x, y) in vl:
                self._hole(self.holes, x, y)
        self.results.pop(name, None)
        self.fails.pop(name, None)
        self.ripcount[name] = self.ripcount.get(name, 0) + 1
        if name not in self.requeue:
            self.requeue.append(name)

    def find_victims(self, code, tree, tm):
        """path ignoring other nets' TRACKS (penalised) -> nets whose tracks block it."""
        w = 0.2
        base = self.padcop
        holes = self.static_holes
        hard = self.free_maps(code, w, base=base)
        soft = self.free_maps(code, w)
        vok = self.via_map(code, base=base, holes=holes) & hard[0] & hard[1]
        src_m = tree & hard
        tgt = tm & hard
        if not src_m.any() or not tgt.any():
            return None
        pen = np.where(hard & ~soft, np.float32(self.cfg.get("cross_penalty", 10.0)), np.float32(0.0)).astype(np.float32)
        ls, ys, xs = np.nonzero(src_m)
        src = np.stack([ls, ys, xs], 1).astype(np.int64)
        if len(src) > 200000:
            src = src[:: len(src) // 200000 + 1]
        _, yy, xx = np.nonzero(tgt)
        tbox = np.array([xx.min(), yy.min(), xx.max(), yy.max()], np.int64)
        p = astar(hard, vok, src, tgt, tbox, VIA_COST, 1.15, self.gscore, self.came, pen, self.dcost)
        if not len(p):
            return None
        rad = int(math.ceil((w / 2 + 0.5 + MARGIN + VIA_D / 2) / G))
        victims = set()
        track = (self.cop > 0) & (self.cop != self.padcop) & (self.cop != code)
        for l in (0, 1):
            m = np.zeros((self.H, self.W), bool)
            sel = (p[:, 0] == l)
            m[p[sel, 1], p[sel, 2]] = True
            # vias on the path touch both layers
            m |= np.zeros_like(m)
            if not m.any():
                continue
            m = ndimage.binary_dilation(m, iterations=rad)
            victims |= set(np.unique(self.cop[l][m & track[l]]).tolist())
        victims.discard(code)
        protected = {self.netcode[n] for n in self.cfg.get('fanout', []) if n in self.netcode}
        prot = victims & protected
        victims -= prot
        pm = np.zeros((2, self.H, self.W), bool)
        for l in (0, 1):
            sel = (p[:, 0] == l)
            pm[l, p[sel, 1], p[sel, 2]] = True
        pm = pm[0] | pm[1]
        pm = ndimage.binary_dilation(pm, iterations=rad)
        return victims, prot, np.stack([pm, pm])

    def remove_items(self, code, area):
        """partial rip: drop this net's segments/vias that touch `area` (2,H,W)."""
        name = self.netname[code]
        keep, gone = [], 0
        for (it, w) in self.results.get(name, []):
            hit = False
            if it[0] == 'via':
                x, y = int(round(it[1])), int(round(it[2]))
                hit = area[0, y, x] or area[1, y, x]
            else:
                _, l, a, b = it
                n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]))) + 1
                for t in np.linspace(0, 1, n + 1):
                    x = int(round(a[0] + (b[0] - a[0]) * t))
                    y = int(round(a[1] + (b[1] - a[1]) * t))
                    if area[l, y, x]:
                        hit = True
                        break
            if hit:
                gone += 1
            else:
                keep.append((it, w))
        if not gone:
            return 0
        self.cop[(self.cop == code) & (self.padcop != code)] = 0
        self.vias[code] = []
        self.holes = self.static_holes.copy()
        for c2, vl in self.vias.items():
            for (x, y) in vl:
                self._hole(self.holes, x, y)
        for (it, w) in keep:
            if it[0] == 'via':
                self.paint_via(code, it[1], it[2])
            else:
                self.paint_track(code, it[2], it[3], w, it[1])
        self.results[name] = keep
        return gone

    def unstubbed_pads(self, code):
        out = []
        trk = (self.cop == code) & (self.padcop != code)
        for i, p in enumerate(self.pads.get(code, [])):
            if len(p['layers']) == 2:
                continue
            l = p['layers'][0]
            if not (ndimage.binary_dilation(p['mask'][l], iterations=2) & trk[l]).any():
                out.append(i)
        return out

    # ------------------------------------------------------------ routing
    def path_to_items(self, path):
        """grid path -> list of ('seg', l, (x,y), (x,y)) / ('via', x, y)."""
        items = []
        if len(path) < 2:
            return items
        start = 0
        i = 1
        while i < len(path):
            l0 = path[i - 1][0]
            if path[i][0] != l0:
                items.append(('via', path[i][2], path[i][1]))
            i += 1
        # split into same-layer runs and merge collinear steps
        runs = []
        cur = [path[0]]
        for p in path[1:]:
            if p[0] != cur[-1][0]:
                runs.append(cur)
                cur = [p]
            else:
                cur.append(p)
        runs.append(cur)
        for run in runs:
            if len(run) < 2:
                continue
            pts = [(run[0][2], run[0][1])]
            d0 = None
            for j in range(1, len(run)):
                d = (run[j][2] - run[j - 1][2], run[j][1] - run[j - 1][1])
                if d0 is not None and d != d0:
                    pts.append((run[j - 1][2], run[j - 1][1]))
                d0 = d
            pts.append((run[-1][2], run[-1][1]))
            for a, b in zip(pts, pts[1:]):
                items.append(('seg', run[0][0], a, b))
        return items

    def route_net(self, code, w_full):
        plist = self.pads.get(code, [])
        if len(plist) < 2:
            return [], []
        # merge pads already connected by copper (e.g. pads overlapping)
        tree = plist[0]['mask'].copy()
        remaining = list(range(1, len(plist)))
        items_all = list(self.results.get(self.netname[code], [])) if self.incremental else []
        if self.incremental:
            comp = self.components(code)

            def roots_of(m):
                r = set(np.unique(comp[m]).tolist())
                r.discard(0)
                return r
            troots = roots_of(plist[0]['mask'])
            if troots:
                tree |= np.isin(comp, list(troots))
            for k in list(remaining):
                pr = roots_of(plist[k]['mask'])
                if pr & troots:
                    remaining.remove(k)
            self.comp_cache = (comp, roots_of)
        failed = []
        widths = [w_full] + [x for x in (0.5, 0.3, 0.2) if x < w_full - 1e-6]
        while remaining:
            # nearest remaining pad to current tree (centre distance)
            ty, tx = np.nonzero(tree[0] | tree[1])
            tys, txs = ty[::max(1, len(ty) // 400)], tx[::max(1, len(tx) // 400)]

            def dist(i):
                cx, cy = plist[i]['center']
                return np.min(np.hypot(txs - cx, tys - cy))
            remaining.sort(key=dist)
            k = remaining[0]
            tm = plist[k]['mask']
            if (tm & tree).any():
                tree |= tm
                remaining.pop(0)
                continue
            path = None
            for w in widths:
                free = self.free_maps(code, w)
                vok = self.via_map(code) & free[0] & free[1]
                src_m = tree & free
                if not src_m.any():
                    src_m = tree.copy()
                    free |= tree
                tgt = tm & free
                if not tgt.any():
                    tgt = tm.copy()
                    free |= tm
                ls, ys, xs = np.nonzero(src_m)
                src = np.stack([ls, ys, xs], 1).astype(np.int64)
                if len(src) > 200000:
                    src = src[:: len(src) // 200000 + 1]
                _, yy, xx = np.nonzero(tgt)
                tbox = np.array([xx.min(), yy.min(), xx.max(), yy.max()], np.int64)
                p = astar(free, vok, src, tgt, tbox, VIA_COST, 1.15, self.gscore, self.came, self.zpen, self.dcost)
                if len(p):
                    path = p
                    break
            if path is None and self.allow_rip:
                fv = self.find_victims(code, tree, tm)
                victims, prot, parea = fv if fv else (None, set(), None)
                if fv and not victims and prot:
                    victims = set()
                if fv is not None and all(self.ripcount.get(self.netname[v], 0) < self.rip_limit
                                   for v in victims) and len(victims) <= self.cfg.get("max_victims", 4):
                    for v in victims:
                        self.rip(v)
                    restub = []
                    for pc in prot:
                        if self.remove_items(pc, parea):
                            restub.append(pc)
                    for w in widths[::-1][:1] + widths[:1]:
                        free = self.free_maps(code, w)
                        vok = self.via_map(code) & free[0] & free[1]
                        src_m = tree & free
                        tgt = tm & free
                        if not src_m.any() or not tgt.any():
                            continue
                        ls, ys, xs = np.nonzero(src_m)
                        src = np.stack([ls, ys, xs], 1).astype(np.int64)
                        _, yy, xx = np.nonzero(tgt)
                        tbox = np.array([xx.min(), yy.min(), xx.max(), yy.max()], np.int64)
                        p = astar(free, vok, src, tgt, tbox, VIA_COST, 1.15, self.gscore,
                                  self.came, self.zpen, self.dcost)
                        if len(p):
                            path = p
                            break
                    if path is not None:
                        self._commit_path(code, path, w, tree, tm, items_all)
                        path = 'done'
                    for pc in restub:
                        its, _ = self.fanout_net(pc, only=self.unstubbed_pads(pc))
                        self.results.setdefault(self.netname[pc], []).extend(its)
            remaining.pop(0)
            if isinstance(path, str):
                continue
            if path is None:
                failed.append((plist[k]['ref'], plist[k]['num']))
                continue
            self._commit_path(code, path, w, tree, tm, items_all)
        return items_all, failed

    def _commit_path(self, code, path, w, tree, tm, items_all):
            items = self.path_to_items([tuple(x) for x in path])
            for it in items:
                if it[0] == 'seg':
                    self.paint_track(code, it[2], it[3], w, it[1])
                else:
                    self.paint_via(code, it[1], it[2])
            # grow tree with new copper (+ the target pad)
            for (l, y, x) in path:
                tree[l, y, x] = True
            for it in items:
                if it[0] == 'via':
                    tree[0, it[2], it[1]] = tree[1, it[2], it[1]] = True
            tree |= tm
            if self.incremental:
                comp, roots_of = self.comp_cache
                pr = roots_of(tm)
                if pr:
                    tree |= np.isin(comp, list(pr))
            items_all += [(it, w) for it in items]

    def fanout_net(self, code, only=None):
        """Each SMD pad of `code` gets a short stub to its own via (plane net)."""
        items_all, failed = [], []
        for i, p in enumerate(self.pads.get(code, [])):
            if only is not None and i not in only:
                continue
            if len(p['layers']) == 2:
                continue            # THT pad: reaches both pours directly
            l = p['layers'][0]
            done = False
            for w in (0.3, 0.2):
                free = self.free_maps(code, w)
                vok = self.via_map(code) & free[0] & free[1]
                src_m = np.zeros_like(free)
                src_m[l] = p['mask'][l] & free[l]
                if not src_m.any():
                    continue
                cx, cy = p['center']
                yy, xx = np.ogrid[:self.H, :self.W]
                disk = (xx - cx) ** 2 + (yy - cy) ** 2 <= (3.0 / G) ** 2
                tgt = np.zeros_like(free)
                tgt[l] = vok & disk
                if not tgt.any():
                    continue
                _, ty, tx = np.nonzero(tgt)
                tbox = np.array([tx.min(), ty.min(), tx.max(), ty.max()], np.int64)
                ls, ys, xs = np.nonzero(src_m)
                src = np.stack([ls, ys, xs], 1).astype(np.int64)
                nov = np.zeros_like(vok)          # no layer change inside a stub
                path = astar(free, nov, src, tgt, tbox, VIA_COST, 1.0, self.gscore, self.came,
                             self.zpen, self.dcost)
                if not len(path):
                    continue
                items = self.path_to_items([tuple(x) for x in path])
                ey, ex = path[-1][1], path[-1][2]
                items.append(('via', ex, ey))
                for it in items:
                    if it[0] == 'seg':
                        self.paint_track(code, it[2], it[3], w, it[1])
                    else:
                        self.paint_via(code, it[1], it[2])
                items_all += [(it, w) for it in items]
                done = True
                break
            if not done:
                failed.append((p['ref'], p['num']))
        return items_all, failed

    def load_existing(self):
        """paint tracks/vias already on the board and keep them as rippable items."""
        n = 0
        for t in self.b.GetTracks():
            code = t.GetNetCode()
            name = self.netname.get(code, '')
            if code <= 0:
                continue
            if t.GetClass() == 'PCB_VIA':
                x, y = self.g(tomm(t.GetPosition().x), tomm(t.GetPosition().y))
                self.paint_via(code, x, y)
                self.results.setdefault(name, []).append((('via', x, y), 0.6))
            else:
                l = 0 if t.GetLayer() == pcbnew.F_Cu else 1
                a = self.g(tomm(t.GetStart().x), tomm(t.GetStart().y))
                b = self.g(tomm(t.GetEnd().x), tomm(t.GetEnd().y))
                w = tomm(t.GetWidth())
                self.paint_track(code, a, b, w, l)
                self.results.setdefault(name, []).append((('seg', l, a, b), w))
            n += 1
        return n

    def components(self, code):
        """connected copper of a net: returns (lab (2,H,W) int, root map)."""
        lab = np.zeros((2, self.H, self.W), np.int64)
        off = 0
        for l in (0, 1):
            m = self.cop[l] == code
            ll, n = ndimage.label(m, structure=np.ones((3, 3)))
            ll[ll > 0] += off
            lab[l] = ll
            off += n
        parent = list(range(off + 1))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        pts = list(self.vias.get(code, []))
        for p in self.pads.get(code, []):          # THT pads join both layers
            if len(p['layers']) == 2:
                ys, xs = np.nonzero(p['mask'][0])
                if len(ys):
                    pts.append((xs[len(xs) // 2], ys[len(ys) // 2]))
        for (x, y) in pts:
            x, y = int(round(x)), int(round(y))
            a, b = lab[0, y, x], lab[1, y, x]
            if a and b:
                parent[find(a)] = find(b)
        roots = np.array([find(i) for i in range(off + 1)])
        return roots[lab]

    def run(self, order, allow_rip=True, rip_limit=4):
        from collections import deque
        self.allow_rip, self.rip_limit = allow_rip, rip_limit
        results, fails = self.results, self.fails
        t0 = time.time()
        q = deque(order)
        steps = 0
        while q and steps < 6 * max(len(order), len(self.netcode)):
            steps += 1
            name = q.popleft()
            code = self.netcode.get(name)
            if code is None:
                continue
            self.requeue = []
            w = self.cfg.get('widths', {}).get(name, self.cfg.get('default_width', 0.2))
            if name in self.cfg.get('fanout', []):
                if self.incremental:
                    items, failed = list(results.get(name, [])), []
                    want = set(self.cfg.get('fanout_pads', []))
                    idx = [i for i, p in enumerate(self.pads.get(code, []))
                           if f"{p['ref']}.{p['num']}" in want]
                    if idx:
                        its, failed = self.fanout_net(code, only=idx)
                        items += its
                else:
                    items, failed = self.fanout_net(code)
            else:
                items, failed = self.route_net(code, w)
            results[name] = items
            if failed:
                fails[name] = failed
            else:
                fails.pop(name, None)
            for v in self.requeue:
                if v != name and v not in q:
                    q.append(v)
            rq = f' ripped={self.requeue}' if self.requeue else ''
            print(f'  {name:14s} {len(items):4d} items  fail={len(failed)}  t={time.time() - t0:5.1f}s{rq}',
                  flush=True)
        for name in q:   # never re-routed (step cap)
            fails.setdefault(name, [('*', 'not routed')])
        return results, fails

    def commit(self, results):
        b = self.b
        for name, items in results.items():
            ni = b.FindNet(name)
            for (it, w) in items:
                if it[0] == 'seg':
                    _, l, a, c = it
                    t = pcbnew.PCB_TRACK(b)
                    ax, ay = self.mmxy(float(a[0]), float(a[1]))
                    cx, cy = self.mmxy(float(c[0]), float(c[1]))
                    t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(ax), pcbnew.FromMM(ay)))
                    t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(cx), pcbnew.FromMM(cy)))
                    t.SetWidth(pcbnew.FromMM(w))
                    t.SetLayer(pcbnew.F_Cu if l == 0 else pcbnew.B_Cu)
                    t.SetNet(ni)
                    b.Add(t)
                else:
                    _, x, y = it
                    v = pcbnew.PCB_VIA(b)
                    mx, my = self.mmxy(float(x), float(y))
                    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(mx), pcbnew.FromMM(my)))
                    v.SetWidth(pcbnew.FromMM(VIA_D))
                    v.SetDrill(pcbnew.FromMM(VIA_DRILL))
                    v.SetViaType(pcbnew.VIATYPE_THROUGH)
                    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                    v.SetNet(ni)
                    b.Add(v)


def main():
    path, cfgp = sys.argv[1], sys.argv[2]
    passes = int(sys.argv[sys.argv.index('--passes') + 1]) if '--passes' in sys.argv else 3
    cfg = json.load(open(cfgp))
    board = pcbnew.LoadBoard(path)
    incremental = '--incremental' in sys.argv  # noqa
    if not incremental:
        for t in list(board.GetTracks()):
            board.Remove(t)
    else:
        # (collect tracks before removing zones: pcbnew 7 python breaks
        #  Tracks() iteration after a zone removal)
        tracks = list(board.GetTracks())
        zones = [z for z in board.Zones() if not z.GetIsRuleArea()]
        for t in tracks:                         # drop stitching vias (locked)
            if t.IsLocked():
                board.Remove(t)
        for z in zones:                          # pours are re-made by finish.py
            board.Remove(z)
    skip = [] if incremental and cfg.get('fanout_pads') else cfg.get('skip', [])
    nets = [n for n in Router(board, cfg).netcode if n and n not in skip]
    first = [n for n in cfg.get('order', []) if n in nets]
    last = [n for n in cfg.get('last', []) if n in nets]
    mid = [n for n in nets if n not in first and n not in last]

    def span(n):
        r = Router.__dict__  # noqa
        return 0
    best = None
    order = first + sorted(mid) + last
    tried = []
    for ps in range(passes):
        print(f'pass {ps + 1}: {len(order)} nets', flush=True)
        R = Router(board, cfg)
        if incremental:
            R.incremental = True
            print('existing items:', R.load_existing(), flush=True)
            for n in cfg.get('rip_first', []):
                if n in R.netcode:
                    R.rip(R.netcode[n])
                    R.ripcount[n] = 0
            R.requeue = []
            if ps == 0:
                order = [n for n in cfg.get('incremental_order', []) if n in nets] or order
        # signal nets: shortest bounding box first
        if ps == 0 and not incremental:
            def bbox(n):
                pl = R.pads.get(R.netcode[n], [])
                if not pl:
                    return 0
                xs = [p['center'][0] for p in pl]
                ys = [p['center'][1] for p in pl]
                return (max(xs) - min(xs)) + (max(ys) - min(ys))
            mid.sort(key=bbox)
            order = first + mid + last
        res, fails = R.run(order, rip_limit=cfg.get('rip_limit', 4))
        nf = sum(len(v) for v in fails.values())
        print(f'pass {ps + 1}: {nf} failed connections: {fails}', flush=True)
        if best is None or nf < best[0]:
            best = (nf, R, res, fails)
        if nf == 0:
            break
        failed_nets = [n for n in order if n in fails and n not in last]
        order = failed_nets + [n for n in order if n not in failed_nets]
        tried.append(fails)
    nf, R, res, fails = best
    if incremental:
        for t in list(board.GetTracks()):
            board.Remove(t)
    R.commit(res)
    pcbnew.SaveBoard(path, board)
    json.dump({'failed': fails}, open(path + '.route.json', 'w'), indent=1)
    print('saved', path, 'failed connections:', nf)


if __name__ == '__main__':
    main()
