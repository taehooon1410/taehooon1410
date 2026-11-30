#!/usr/bin/env python3
"""DIY Flipper Ethernet passive-tap module (PCB_BUILD_SPEC.md ch. 9).

60 x 40 mm, 2 layers.  Two non-magnetic RJ45 (J1/J2) pass pairs A (1/2) and
B (3/6) straight through; each pair is sampled through one HX1198FNL into the
RX input of its own W5500.  P1 (2x8 right-angle male) mates with main-board J3.
W5500 support circuit = WIZnet W5500 datasheet v1.1.0 reference schematic.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'hw', 'tools'))
import pcbnew  # noqa: E402
from pcbgen import Design, NC, write_project  # noqa: E402
from lcsc import LCSC  # noqa: E402

d = Design('DIYFLIP ETH tap v0.1', 60.0, 40.0, 2.0)
# All SMT parts (R/C/crystals/LDO/EEPROM) are on the BOTTOM side so JLC assembles
# one side only; W5500, HX1198, RJ45 and P1 are hand-soldered on the top side.
_R, _C = d.R, d.C
d.R = lambda *a, **k: _R(*a, **dict(k, side='B'))
d.C = lambda *a, **k: _C(*a, **dict(k, side='B'))
W, H = d.w, d.h
L = LCSC.get
# 3 holes: the bottom-right corner is taken by P1
d.holes = [(3.0, 3.0), (W - 3.0, 3.0), (3.0, H - 3.0)]
V33 = '+3V3_ETH'

# ------------------------------------------------------------ RJ45 pass-through
RJ = 'Connector_RJ:RJ45_Amphenol_54602-x08_Horizontal'
for ref, x in (('J1', 18.5), ('J2', 38.0)):
    d.add(ref, RJ, 'RJ45 non-magnetic', {
        '1': 'TAP_A+', '2': 'TAP_A-', '3': 'TAP_B+', '6': 'TAP_B-',
        '4': NC, '5': NC, '7': NC, '8': NC}, lcsc=L('RJ45-54602-908'),
        at=(x, 13.97), rot=180, smt=False)

# ------------------------------------------------------------ transformers
# HX1198FNL: chip side 1 TD+ 2 TCT 3 TD- | 6 RD+ 7 RCT 8 RD-
#            line side 16 TX+ 15 CMT 14 TX- | 11 RX+ 10 CMT 9 RX-   4,5,12,13 NC
# Only the RX winding is used; line-side centre tap left open (passive tap).
for ref, ch, at in (('T1', 'A', (11.0, 25.0)), ('T2', 'B', (27.5, 25.0))):
    d.add(ref, 'custom:Pulse_HX1198FNL', 'HX1198FNL', {
        '11': f'TAP_{ch}+', '9': f'TAP_{ch}-', '10': NC,
        '6': f'RX{ch}+', '8': f'RX{ch}-', '7': f'RX{ch}_CT',
        '1': NC, '2': NC, '3': NC, '14': NC, '15': NC, '16': NC,
        '4': NC, '5': NC, '12': NC, '13': NC},
        lcsc='', note='HX1198FNL not stocked at JLC; HX1198NL C5739858 claimed equivalent - verify',
        at=at, rot=0, smt=False)
    d.R(f'R{1 if ch == "A" else 4}', '49.9', f'RX{ch}+', f'RX{ch}_CT', lcsc=L('49.9R'),
        near=(at[0] + 7, at[1] - 3))
    d.R(f'R{2 if ch == "A" else 5}', '49.9', f'RX{ch}-', f'RX{ch}_CT', lcsc=L('49.9R'),
        near=(at[0] + 7, at[1] + 1))
    d.C(f'C{1 if ch == "A" else 2}', '10nF', f'RX{ch}_CT', 'GND', lcsc=L('10nF'),
        near=(at[0] + 7, at[1] + 4))


# ------------------------------------------------------------ W5500 x2
def w5500(ref, ch, cs_net, at, n0, rot=0):
    """W5500 LQFP-48 pins (datasheet v1.1.0 table 1)."""
    pins = {
        '1': NC, '2': NC,                          # TXN/TXP unused (receive-only tap)
        '3': 'GND', '4': V33, '5': f'RX{ch}-', '6': f'RX{ch}+', '7': NC, '8': V33,
        '9': 'GND', '10': f'{ref}_EXRES', '11': V33, '12': NC, '13': NC, '14': 'GND',
        '15': V33, '16': 'GND', '17': V33, '18': NC,   # VBG must float
        '19': 'GND', '20': f'{ref}_TOCAP', '21': V33, '22': f'{ref}_1V2',
        '23': 'GND',                               # RSVD -> GND
        '24': NC, '25': NC, '26': NC, '27': NC,    # LED outputs unused
        '28': V33, '29': 'GND', '30': f'{ref}_XI', '31': f'{ref}_XO',
        '32': cs_net, '33': 'SPI_SCK', '34': 'SPI_MISO', '35': 'SPI_MOSI',
        '36': 'EXP_INT', '37': 'ETH_RST',
        '38': NC, '39': NC, '40': NC, '41': NC, '42': NC,  # RSVD (internal pull-down)
        '43': NC, '44': NC, '45': NC,              # PMODE: internal pull-ups = auto-neg all
        '46': NC, '47': NC, '48': 'GND'}
    d.add(ref, 'Package_QFP:LQFP-48_7x7mm_P0.5mm', 'W5500', pins, lcsc=L('W5500'),
          at=at, rot=rot, smt=False)
    x, y = at
    n = n0
    d.R(f'R{n}', '12.4k 1%', f'{ref}_EXRES', 'GND', lcsc=L('12.4k'), near=(x - 4, y + 1)); n += 1
    d.C(f'C{n}', '4.7uF', f'{ref}_TOCAP', 'GND', lcsc=L('4.7uF'), near=(x - 4, y + 3)); n += 1
    d.C(f'C{n}', '10nF', f'{ref}_1V2', 'GND', lcsc=L('10nF'), near=(x - 4, y - 1)); n += 1
    for k, near in enumerate(((x - 2, y - 2), (x + 2, y - 2), (x - 2, y + 2), (x + 2, y + 2),
                              (x, y))):
        d.C(f'C{n}', '100nF', V33, 'GND', lcsc=L('100nF'), near=near); n += 1
    d.C(f'C{n}', '10uF', V33, 'GND', size='0805', lcsc=L('10uF'), near=(x + 4, y)); n += 1
    # 25 MHz crystal (C9006, CL 12 pF): 3225 pads 1 X1, 2 GND, 3 X2, 4 GND
    d.add(f'Y{1 if ch == "A" else 2}', 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm', '25MHz',
          {'1': f'{ref}_XI', '2': 'GND', '3': f'{ref}_XO', '4': 'GND'}, lcsc=L('XTAL25M'),
          near=(x + 3, y - 3), side='B')
    d.C(f'C{n}', '18pF', f'{ref}_XI', 'GND', lcsc=L('18pF'), near=(x + 1, y - 5)); n += 1
    d.C(f'C{n}', '18pF', f'{ref}_XO', 'GND', lcsc=L('18pF'), near=(x + 5, y - 5)); n += 1
    return n


n = w5500('U1', 'A', 'EXP_CS', (48.5, 11.0), 10)
n = w5500('U2', 'B', 'ONEWIRE', (47.5, 25.0), 30, rot=270)

d.R('R7', '10k', V33, 'ETH_RST', lcsc=L('10k'), near=(44, 21))
d.C('C3', '100nF', 'ETH_RST', 'GND', lcsc=L('100nF'), near=(44, 23))

# ------------------------------------------------------------ power + ID EEPROM
# ME6211C33: 1 VIN 2 VSS 3 CE 4 NC 5 VOUT
d.add('U3', 'Package_TO_SOT_SMD:SOT-23-5', 'ME6211C33', {'1': 'VBAT', '2': 'GND', '3': 'VBAT',
      '4': NC, '5': V33}, lcsc=L('ME6211C33'), near=(7, 36), side='B')
d.C('C4', '1uF', 'VBAT', 'GND', lcsc=L('1uF'), near=(4, 30))
d.C('C5', '10uF', V33, 'GND', size='0805', lcsc=L('10uF'), near=(10, 36.5))
# 24C02: 1-3 A0-A2, 4 GND, 5 SDA, 6 SCL, 7 WP, 8 VCC
d.add('U4', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 'AT24C02', {'1': 'GND', '2': 'GND', '3': 'GND',
      '4': 'GND', '5': 'I2C_SDA', '6': 'I2C_SCL', '7': 'GND', '8': V33}, lcsc=L('AT24C02'),
      near=(19, 35.5), side='B')
d.C('C6', '100nF', V33, 'GND', lcsc=L('100nF'), near=(15, 34))

# ------------------------------------------------------------ P1 (mates with main J3)
P1 = {'1': NC, '2': NC, '3': 'GND', '4': 'GND', '5': 'SPI_SCK', '6': 'SPI_MOSI',
      '7': 'SPI_MISO', '8': 'EXP_CS', '9': 'I2C_SDA', '10': 'I2C_SCL', '11': NC, '12': NC,
      '13': 'EXP_INT', '14': 'ONEWIRE', '15': 'VBAT', '16': 'GND'}
d.add('P1', 'Connector_PinHeader_2.54mm:PinHeader_2x08_P2.54mm_Horizontal', 'to main J3', P1,
      at=(56.5, H - 6.5), rot=270, smt=False)

F, B = pcbnew.F_SilkS, pcbnew.B_SilkS
d.texts += [('DIYFLIP ETH TAP v0.1', 18.0, 37.6, 1.0, F, 0),
            ('TAP: J1 <-> J2 pass-through', 18.0, 20.5, 0.8, F, 0),
            ('P1 = main J3 (1:5V 2:3V3 15:BAT)', 30.0, 37.0, 0.8, B, 0)]


def rules(des, nets):
    e = []
    for ref in ('U1', 'U2'):
        p = [q for q in des.parts if q.ref == ref][0]
        if p.pads['18'] is not None:
            e.append(f'{ref} VBG must float')
        if p.pads['1'] is not None or p.pads['2'] is not None:
            e.append(f'{ref} TX must be NC')
    return e


if __name__ == '__main__':
    out = os.path.join(ROOT, 'out', 'eth')
    os.makedirs(out, exist_ok=True)
    errs, warns, rep = d.erc([rules])
    open(os.path.join(out, 'erc.txt'), 'w').write(rep)
    print(f'ERC: {len(errs)} errors, {len(warns)} warnings')
    for x in errs + warns:
        print('  ', x)
    if errs:
        sys.exit(1)
    pcb = os.path.join(HERE, 'eth.kicad_pcb')
    d.build(pcb)
    write_project(os.path.join(HERE, 'eth.kicad_pro'),
                  open(os.path.join(ROOT, 'hw', 'tools', 'jlc.kicad_dru')).read())
    import json
    json.dump([{'ref': q.ref, 'value': q.value, 'fp': q.fp, 'lcsc': q.lcsc, 'side': q.side,
                'smt': q.smt, 'dnp': q.dnp, 'note': q.note} for q in d.parts],
              open(os.path.join(HERE, 'parts.json'), 'w'), indent=1)
    print('wrote', pcb)
