"""Builds hw/lib/custom.pretty.

* ESP32-S3-WROOM-1_JLC : KiCad's RF_Module:ESP32-S3-WROOM-1 with
  - the 0.2 mm thermal vias in the EP removed (JLCPCB min. drill is 0.3 mm;
    the EP is tied to GND by its own pad + the bottom GND pour + stitching vias)
  - the courtyard reduced to the module body (18 x 25.5 mm, Espressif
    ESP32-S3-WROOM-1 datasheet v1.x, ch. "Physical dimensions") because the
    stock courtyard includes the antenna keep-out, which on this board lies
    completely outside the PCB edge.  The antenna keep-out rule area is kept.
* iButton_Contact_D9 : centre pad dia 3 mm (data line) + GND ring
  (ID 6.0 / OD 9.0 mm).  Matches the usual DS1990 fob (contact face dia ~16 mm,
  centre lid ~5 mm, outer rim = GND).
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, 'custom.pretty')
os.makedirs(LIB, exist_ok=True)

# ---------------------------------------------------------------- ESP32-S3
def children(s):
    """split the top-level children of an s-expression '(footprint ...)'."""
    out, depth, i0, instr = [], 0, None, False
    for i, ch in enumerate(s):
        if ch == '"' and s[i - 1] != '\\':
            instr = not instr
        if instr:
            continue
        if ch == '(':
            depth += 1
            if depth == 2:
                i0 = i
        elif ch == ')':
            if depth == 2:
                out.append(s[i0:i + 1])
            depth -= 1
    return out


src = open('/usr/share/kicad/footprints/RF_Module.pretty/ESP32-S3-WROOM-1.kicad_mod').read()
head = src[:src.index('(', 1)]
keep = []
for c in children(src):
    if c.startswith('(pad') and ' thru_hole ' in c:
        continue                                   # 0.2 mm EP vias
    if '"F.CrtYd"' in c:
        continue                                   # antenna-inclusive courtyard
    keep.append(c)
X0, Y0, X1, Y1 = -9.75, -13.0, 9.75, 13.25
for (a, b, c, d) in ((X0, Y0, X1, Y0), (X1, Y0, X1, Y1), (X1, Y1, X0, Y1), (X0, Y1, X0, Y0)):
    keep.append(f'(fp_line (start {a} {b}) (end {c} {d}) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))')
txt = head.replace('"ESP32-S3-WROOM-1"', '"ESP32-S3-WROOM-1_JLC"', 1) + '\n  ' + '\n  '.join(keep) + '\n)\n'
open(os.path.join(LIB, 'ESP32-S3-WROOM-1_JLC.kicad_mod'), 'w').write(txt)

# ---------------------------------------------------------------- iButton
IBUTTON = """(footprint "iButton_Contact_D9" (version 20221018) (generator pcbnew)
  (layer "F.Cu")
  (descr "iButton / DS1990 touch contact: centre pad D3 (1-Wire), GND ring ID6 OD9")
  (attr smd)
  (fp_text reference "REF**" (at 0 -5.6) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))
  (fp_text value "iButton" (at 0 5.6) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))
  (fp_line (start -5 -5) (end 5 -5) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))
  (fp_line (start 5 -5) (end 5 5) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))
  (fp_line (start 5 5) (end -5 5) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))
  (fp_line (start -5 5) (end -5 -5) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))
  (fp_circle (center 0 0) (end 4.8 0) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS"))
  (pad "1" smd circle (at 0 0) (size 3 3) (layers "F.Cu" "F.Mask"))
  (pad "2" smd custom (at 3.75 0) (size 0.6 0.6) (layers "F.Cu" "F.Mask")
    (options (clearance outline) (anchor circle))
    (primitives (gr_circle (center -3.75 0) (end -0.0 0) (width 1.5) (fill none))))
)
"""
with open(os.path.join(LIB, 'iButton_Contact_D9.kicad_mod'), 'w') as f:
    f.write(IBUTTON)
print('custom.pretty:', sorted(os.listdir(LIB)))

# ---------------------------------------------------------------- HX1198FNL
# Pulse HX1198FNL datasheet rev A, drawing HX1198FNL-13, "suggested pad layout":
# 16 pads 0.76 x 1.65 mm, pitch 1.27 mm, inner pad edges 6.86 mm apart, outer
# 10.16 mm -> row centres +-4.255 mm.  Body 12.70 x 9.09 mm.
# Pin 1 top-left, 1..8 down the left row, 9..16 up the right row.
pads = []
for i in range(8):
    y = -4.445 + i * 1.27
    pads.append(f'  (pad "{i + 1}" smd rect (at -4.255 {y:.3f}) (size 1.65 0.76) '
                f'(layers "F.Cu" "F.Paste" "F.Mask"))')
    pads.append(f'  (pad "{16 - i}" smd rect (at 4.255 {y:.3f}) (size 1.65 0.76) '
                f'(layers "F.Cu" "F.Paste" "F.Mask"))')
HX = f"""(footprint "Pulse_HX1198FNL" (version 20221018) (generator pcbnew)
  (layer "F.Cu")
  (descr "Pulse HX1198FNL 10/100 LAN transformer, SMD-16, land pattern per datasheet drawing HX1198FNL-13")
  (attr smd)
  (fp_text reference "REF**" (at 0 -7.6) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.15))))
  (fp_text value "HX1198FNL" (at 0 7.6) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.15))))
  (fp_line (start -4.545 -6.35) (end 4.545 -6.35) (stroke (width 0.1) (type solid)) (layer "F.Fab"))
  (fp_line (start 4.545 -6.35) (end 4.545 6.35) (stroke (width 0.1) (type solid)) (layer "F.Fab"))
  (fp_line (start 4.545 6.35) (end -4.545 6.35) (stroke (width 0.1) (type solid)) (layer "F.Fab"))
  (fp_line (start -4.545 6.35) (end -4.545 -6.35) (stroke (width 0.1) (type solid)) (layer "F.Fab"))
  (fp_line (start -3.2 -6.45) (end 3.2 -6.45) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
  (fp_line (start -3.2 6.45) (end 3.2 6.45) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
  (fp_circle (center -3.0 -5.6) (end -2.75 -5.6) (stroke (width 0.12) (type solid)) (fill solid) (layer "F.SilkS"))
  (fp_line (start -5.4 -6.6) (end 5.4 -6.6) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))
  (fp_line (start 5.4 -6.6) (end 5.4 6.6) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))
  (fp_line (start 5.4 6.6) (end -5.4 6.6) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))
  (fp_line (start -5.4 6.6) (end -5.4 -6.6) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))
""" + '\n'.join(pads) + '\n)\n'
with open(os.path.join(LIB, 'Pulse_HX1198FNL.kicad_mod'), 'w') as f:
    f.write(HX)
print('custom.pretty:', sorted(os.listdir(LIB)))
