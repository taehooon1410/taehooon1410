#!/usr/bin/env python3
"""DIY Flipper (ESP32-S3) main board — netlist + placement source.

Run with KiCad's python:   python3 hw/main/gen_main.py
Produces hw/main/main.kicad_pcb (+ .kicad_pro/.kicad_dru) and out/main/erc.txt.

Netlist = PCB_BUILD_SPEC.md chapter 4 (final).  Every part maps KiCad *pad
numbers* to nets; the datasheet pin name for each pad is in the comment.
Coordinates: origin = board top-left, x right, y down, mm.  side 'B' = bottom.
SPEC-DEVIATION notes mark the few places where the spec could not be followed
literally.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'hw', 'tools'))
import pcbnew  # noqa: E402
from pcbgen import Design, NC, write_project  # noqa: E402
from lcsc import LCSC  # noqa: E402

d = Design('DIYFLIP main v0.1', 95.0, 45.0, 3.0)
W, H = d.w, d.h
L = LCSC.get

# M2 mounting holes, 3.5 mm in from the corners.
# SPEC-DEVIATION: the top-right corner is occupied by the ESP32 module whose
# antenna must overhang the right edge, so that hole moves left to x=74.
d.holes = [(3.5, 3.5), (74.0, 3.5), (3.5, H - 3.5), (W - 3.5, H - 3.5)]

SOT23 = 'Package_TO_SOT_SMD:SOT-23'
SOT236 = 'Package_TO_SOT_SMD:SOT-23-6'

# ============================================================ 4.1 USB / charge
# USB-C, mouth flush with the bottom edge.  HRO TYPE-C-31-M-12 pads:
# A1/B12/A12/B1 GND, A4/A9/B4/B9 VBUS, A5 CC1, B5 CC2, A6/B6 D+, A7/B7 D-,
# A8/B8 SBU, S1 shield.
d.add('J1', 'Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12', 'USB-C 16P',
      {'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND', 'S1': 'GND',
       'A4': 'VBUS', 'A9': 'VBUS', 'B4': 'VBUS', 'B9': 'VBUS',
       'A5': 'CC1', 'B5': 'CC2', 'A6': 'USB_DP', 'B6': 'USB_DP',
       'A7': 'USB_DN', 'B7': 'USB_DN', 'A8': NC, 'B8': NC},
      lcsc=L('TYPE-C-31-M-12'), at=(47.0, H - 3.65), smt=False)
d.R('R1', '5.1k', 'CC1', 'GND', lcsc=L('5.1k'), near=(43.5, 34.5))
d.R('R2', '5.1k', 'CC2', 'GND', lcsc=L('5.1k'), near=(50.5, 34.5))
# USBLC6-2SC6: 1 I/O1, 2 GND, 3 I/O2, 4 I/O2, 5 VBUS, 6 I/O1
d.add('U5', SOT236, 'USBLC6-2SC6',
      {'1': 'USB_DP', '6': 'USB_DP', '3': 'USB_DN', '4': 'USB_DN', '2': 'GND', '5': 'VBUS'},
      lcsc=L('USBLC6-2SC6'), near=(47.0, 33.0))

# TP4056 ESOP-8: 1 TEMP, 2 PROG, 3 GND, 4 VCC, 5 BAT, 6 STDBY, 7 CHRG, 8 CE, 9 EP
d.add('U1', 'Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm', 'TP4056',
      {'1': 'GND', '2': 'PROG', '3': 'GND', '4': 'VBUS', '5': 'VBAT', '6': 'FULL_N',
       '7': 'CHG_N', '8': 'VBUS', '9': 'GND'}, lcsc=L('TP4056'), near=(33.0, 39.0))
d.R('R3', '2.4k', 'PROG', 'GND', lcsc=L('2.4k'), near=(33, 35))
d.C('C1', '10uF', 'VBUS', 'GND', size='0805', lcsc=L('10uF'), near=(37.5, 39))
d.C('C2', '10uF', 'VBAT', 'GND', size='0805', lcsc=L('10uF'), near=(28.5, 39))
d.R('R4', '1k', 'VBUS', 'LEDR_A', lcsc=L('1k'), near=(36, 32))
d.add('D2', 'LED_SMD:LED_0603_1608Metric', 'RED', {'1': 'CHG_N', '2': 'LEDR_A'},   # 1=K 2=A
      lcsc=L('LED_RED'), near=(36, 30))
d.R('R5', '1k', 'VBUS', 'LEDG_A', lcsc=L('1k'), near=(39, 32))
d.add('D3', 'LED_SMD:LED_0603_1608Metric', 'GREEN', {'1': 'FULL_N', '2': 'LEDG_A'},
      lcsc=L('LED_GREEN'), near=(39, 30))

# battery + DW01A / FS8205A protection (system GND = P-)
# JST-PH: pad 1 = BAT+, pad 2 = BAT-  (silk marks + / -; check your cell's lead order!)
d.add('J4', 'Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal', 'BAT JST-PH',
      {'1': 'VBAT', '2': 'BAT_N', 'MP': NC}, lcsc=L('S2B-PH-SM4-TB'), side='B',
      at=(24.0, 38.0), rot=0, smt=False, labels={'1': '+', '2': '-', '_off': (0, -4.6, 1.2)})
d.R('R6', '100', 'VBAT', 'DW_VCC', lcsc=L('100R'), near=(20, 36))
d.C('C3', '100nF', 'DW_VCC', 'BAT_N', lcsc=L('100nF'), near=(20, 38))
# DW01A: 1 OD, 2 CS, 3 OC, 4 TD, 5 VCC, 6 GND
d.add('U2', SOT236, 'DW01A',
      {'1': 'DW_OD', '2': 'DW_CS', '3': 'DW_OC', '4': NC, '5': 'DW_VCC', '6': 'BAT_N'},
      lcsc=L('DW01A'), near=(22, 41))
d.R('R7', '1k', 'DW_CS', 'GND', lcsc=L('1k'), near=(18, 41))
# FS8205A: 1,8 D  2,3 S1  4 G1  5 G2  6,7 S2
d.add('Q1', 'Package_SO:TSSOP-8_4.4x3mm_P0.65mm', 'FS8205A',
      {'1': 'FS_D', '8': 'FS_D', '2': 'BAT_N', '3': 'BAT_N', '4': 'DW_OD', '5': 'DW_OC',
       '6': 'GND', '7': 'GND'}, lcsc=L('FS8205A'), near=(27, 42.5))

# ============================================================ 4.2 power path
# SS14 (SMA): pad 1 = K, pad 2 = A
d.add('D4', 'Diode_SMD:D_SMA', 'SS14', {'1': 'VSYS', '2': 'VBUS'}, lcsc=L('SS14'), near=(57, 41))
# AO3401A: 1 G, 2 S, 3 D   -> D=VBAT, S=VSYS (body diode VBAT->VSYS)
d.add('Q2', SOT23, 'AO3401A', {'1': 'VBUS', '2': 'VSYS', '3': 'VBAT'},
      lcsc=L('AO3401A'), near=(57, 36.5))
d.R('R8', '100k', 'VBUS', 'GND', lcsc=L('100k'), near=(54, 34))
# Slide switch MSK12C02 (C&K PCM12 footprint-compatible): 1 / 2(common) / 3
d.add('SW1', 'Button_Switch_SMD:SW_SPDT_PCM12', 'MSK12C02',
      {'1': 'VSYS', '2': 'VSYS_SW', '3': NC}, lcsc=L('MSK12C02'), at=(3.0, 33.0), rot=270,
      smt=False)
# AP2112K-3.3: 1 VIN, 2 GND, 3 EN, 4 NC, 5 VOUT
d.add('U3', 'Package_TO_SOT_SMD:SOT-23-5', 'AP2112K-3.3',
      {'1': 'VSYS_SW', '2': 'GND', '3': 'VSYS_SW', '4': NC, '5': '+3V3'},
      lcsc=L('AP2112K-3.3'), near=(10, 31))
d.C('C4', '10uF', 'VSYS_SW', 'GND', size='0805', lcsc=L('10uF'), near=(8, 28))
d.C('C5', '10uF', '+3V3', 'GND', size='0805', lcsc=L('10uF'), near=(13, 28))
d.R('R9', '100k', 'VBAT', 'BAT_ADC', lcsc=L('100k'), near=(17, 33))
d.R('R10', '100k', 'BAT_ADC', 'GND', lcsc=L('100k'), near=(17, 31))
d.C('C6', '100nF', 'BAT_ADC', 'GND', lcsc=L('100nF'), near=(20, 31))
d.add('D13', 'Diode_SMD:D_SMA', 'SS14', {'1': 'VBUS_5V', '2': 'VBUS'}, lcsc=L('SS14'),
      near=(44, 30))

# ============================================================ 4.3 ESP32-S3
# Bottom side, antenna overhanging the right board edge.
# WROOM-1 pads: 1 GND 2 3V3 3 EN 4 IO4 5 IO5 6 IO6 7 IO7 8 IO15 9 IO16 10 IO17
# 11 IO18 12 IO8 13 IO19 14 IO20 15 IO3 16 IO46 17 IO9 18 IO10 19 IO11 20 IO12
# 21 IO13 22 IO14 23 IO21 24 IO47 25 IO48 26 IO45 27 IO0 28 IO35 29 IO36
# 30 IO37 31 IO38 32 IO39 33 IO40 34 IO41 35 IO42 36 RXD0 37 TXD0 38 IO2
# 39 IO1 40 GND 41 EP(GND)
d.add('U4', 'custom:ESP32-S3-WROOM-1_JLC', 'ESP32-S3-WROOM-1-N16R8', {
    '1': 'GND', '2': '+3V3', '3': 'EN', '4': 'IR_RX', '5': 'IR_TX', '6': 'RF125_CARRIER',
    '7': 'RF125_DEMOD', '8': 'RF125_MOD', '9': 'EXP_CS', '10': 'PN532_IRQ', '11': 'I2C_SCL',
    '12': 'I2C_SDA', '13': 'USB_DN', '14': 'USB_DP', '15': 'LED_RGB', '16': 'VIBRO',
    '17': 'CC_GDO0', '18': 'CC_CS', '19': 'SPI_MOSI', '20': 'SPI_SCK', '21': 'SPI_MISO',
    '22': 'EXP_INT', '23': 'ONEWIRE', '24': 'BTN_RIGHT', '25': 'BTN_OK', '26': 'BUZZER',
    '27': 'BTN_BACK', '28': NC, '29': NC, '30': NC,          # IO35-37: octal PSRAM, never use
    '31': 'SD_CMD', '32': 'SD_CLK', '33': 'SD_D0', '34': 'BTN_DOWN', '35': 'BTN_LEFT',
    '36': 'EXP_RX', '37': 'EXP_TX', '38': 'BTN_UP', '39': 'BAT_ADC', '40': 'GND', '41': 'GND'},
    lcsc=L('ESP32-S3-WROOM-1-N16R8'), side='B', at=(88.5, 11.5), rot=90, smt=False)
d.R('R11', '10k', '+3V3', 'EN', lcsc=L('10k'), near=(89, 17.5))
d.C('C7', '1uF', 'EN', 'GND', lcsc=L('1uF'), near=(87, 17.5))
d.add('SW8', 'Button_Switch_SMD:SW_SPST_PTS810', 'RESET', {'1': 'EN', '2': 'GND'},
      lcsc=L('PTS810'), at=(4.5, 12.5), rot=90, smt=False)
d.C('C8', '22uF', '+3V3', 'GND', size='0805', lcsc=L('22uF'), near=(93, 17.5))
d.C('C9', '100nF', '+3V3', 'GND', lcsc=L('100nF'), near=(91, 15))
d.R('R12', '10k', '+3V3', 'BTN_BACK', lcsc=L('10k'), near=(80, 9))

# D-pad (front, x 60-86), TL3342: pads 1-1 / 2-2 are internally paired
TACT = 'Button_Switch_SMD:SW_SPST_TL3342'
for ref, net, at, rot in (('SW2', 'BTN_UP', (73.0, 20.0), 0), ('SW3', 'BTN_DOWN', (73.0, 34.0), 0),
                          ('SW4', 'BTN_LEFT', (65.5, 27.0), 90), ('SW5', 'BTN_RIGHT', (80.5, 27.0), 90),
                          ('SW6', 'BTN_OK', (73.0, 27.0), 0), ('SW7', 'BTN_BACK', (84.5, 38.0), 0)):
    d.add(ref, TACT, net.split('_')[1], {'1': net, '2': 'GND'}, lcsc=L('TL3342'),
          at=at, rot=rot, smt=False)

# ============================================================ 4.4 modules
# CC1101 E07-M1101D 2x4 2.54 socket — pin order per Ebyte datasheet
# (1 GND 2 VCC 3 GDO0 4 CSN 5 SCK 6 MOSI 7 MISO/GDO1 8 GDO2). VERIFY with your module.
CC_PINS = {'1': 'GND', '2': '+3V3', '3': 'CC_GDO0', '4': 'CC_CS', '5': 'SPI_SCK',
           '6': 'SPI_MOSI', '7': 'SPI_MISO', '8': NC}
CC_LBL = {'1': 'GND', '2': 'VCC', '3': 'GD0', '4': 'CSN', '5': 'SCK', '6': 'MOSI', '7': 'MISO', '8': 'GD2'}
d.add('U6', 'Connector_PinSocket_2.54mm:PinSocket_2x04_P2.54mm_Vertical', 'CC1101 E07-M1101D',
      CC_PINS, side='B', at=(13.0, 12.5), rot=0, smt=False,
)
d.C('C10', '10uF', '+3V3', 'GND', size='0805', lcsc=L('10uF'), near=(16, 9))
d.C('C11', '100nF', '+3V3', 'GND', lcsc=L('100nF'), near=(16, 12))
# PN532 V3: wired in the order VCC GND SDA SCL IRQ RSTO (spec)
d.add('U7', 'Connector_PinSocket_2.54mm:PinSocket_1x06_P2.54mm_Vertical', 'PN532 V3',
      {'1': '+3V3', '2': 'GND', '3': 'I2C_SDA', '4': 'I2C_SCL', '5': 'PN532_IRQ', '6': NC},
      side='B', at=(8.0, 31.0), rot=0, smt=False,
      labels={'1': 'VCC', '2': 'GND', '3': 'SDA', '4': 'SCL', '5': 'IRQ', '6': 'RSTO',
              '_off': (2.6, 0, 0.8)})
# SH1106 OLED: VCC GND SCL SDA (most common 1.3" I2C order — VERIFY, some are GND VCC ..)
d.add('U8', 'Connector_PinSocket_2.54mm:PinSocket_1x04_P2.54mm_Vertical', 'SH1106 OLED',
      {'1': '+3V3', '2': 'GND', '3': 'I2C_SCL', '4': 'I2C_SDA'},
      at=(16.0, 2.6), rot=90, smt=False,
      labels={'1': 'VCC', '2': 'GND', '3': 'SCL', '4': 'SDA', '_off': (0, 2.4, 0.8)})
d.R('R13', '4.7k', '+3V3', 'I2C_SDA', lcsc=L('4.7k'), near=(26, 6),
    note='DNP if all I2C modules have pull-ups')
d.R('R14', '4.7k', '+3V3', 'I2C_SCL', lcsc=L('4.7k'), near=(26, 8),
    note='DNP if all I2C modules have pull-ups')

# ============================================================ 4.5 IR
d.R('R15', '1k', 'IR_TX', 'IR_B', lcsc=L('1k'), near=(64, 9))
d.add('Q3', SOT23, 'S8050', {'1': 'IR_B', '2': 'GND', '3': 'IR_K'},  # 1 B 2 E 3 C
      lcsc=L('S8050'), near=(60, 9))
# THT 3 mm IR LEDs, lens over the top edge. pad 1 = K, pad 2 = A
d.add('D5', 'LED_THT:LED_D3.0mm_Horizontal_O1.27mm_Z2.0mm', 'IR940', {'1': 'IR_K', '2': 'IR_A1'},
      at=(55.0, 2.6), rot=180, smt=False)
d.add('D6', 'LED_THT:LED_D3.0mm_Horizontal_O1.27mm_Z2.0mm', 'IR940', {'1': 'IR_K', '2': 'IR_A2'},
      at=(60.5, 2.6), rot=180, smt=False)
d.R('R16', '22', 'VSYS', 'IR_A1', size='0805', lcsc=L('22R0805'), near=(53, 7))
d.R('R17', '22', 'VSYS', 'IR_A2', size='0805', lcsc=L('22R0805'), near=(57, 7))
d.R('R18', '100', '+3V3', 'IR_VS', lcsc=L('100R'), near=(68, 8))
d.C('C12', '4.7uF', 'IR_VS', 'GND', lcsc=L('4.7uF'), near=(71, 8))
# VS1838B / TSOP38238: 1 OUT 2 GND 3 VS
d.add('U9', 'Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical', 'VS1838B',
      {'1': 'IR_RX', '2': 'GND', '3': 'IR_VS'}, at=(64.0, 2.6), rot=90, smt=False,
      labels={'1': 'O', '2': 'G', '3': 'V', '_off': (0, 2.3, 0.8)})

# ============================================================ 4.6 125 kHz RFID
RF = (33.0, 20.0)
d.R('R19', '1k', 'RF125_CARRIER', 'RF_B', lcsc=L('1k'), near=(28, 15))
d.add('Q4', SOT23, 'S8050', {'1': 'RF_B', '2': 'RF_E', '3': 'VSYS'}, lcsc=L('S8050'), near=(31, 14))
d.add('Q5', SOT23, 'S8550', {'1': 'RF_B', '2': 'RF_E', '3': 'GND'}, lcsc=L('S8550'), near=(35, 14))
d.R('R20', '47', 'RF_E', 'RF_R', size='0805', lcsc=L('47R0805'), near=(39, 15))
d.C('C13', '4.7nF C0G 100V', 'RF_R', 'COIL_HI', size='0805', lcsc=L('4.7nF100V'), near=(42, 18))
d.add('J5', 'Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical', 'COIL 345uH',
      {'1': 'COIL_HI', '2': 'GND'}, side='B', at=(46.0, 22.0), rot=0, smt=False,
      labels={'1': 'L', '2': 'G', '_off': (-2.0, 0, 0.8)})
d.add('D9', 'Diode_SMD:D_SOD-123', '1N4148W', {'1': 'EMU_D', '2': 'COIL_HI'},   # 1=K 2=A
      lcsc=L('1N4148W'), near=(42, 23))
d.add('Q6', SOT23, '2N7002', {'1': 'RF_MOD_G', '2': 'GND', '3': 'EMU_D'},       # 1 G 2 S 3 D
      lcsc=L('2N7002'), near=(42, 27))
d.R('R21', '1k', 'RF125_MOD', 'RF_MOD_G', lcsc=L('1k'), near=(38, 28))
d.R('R22', '100k', 'RF_MOD_G', 'GND', lcsc=L('100k'), near=(38, 26))
d.add('D7', 'Diode_SMD:D_SOD-123', '1N4148W', {'1': 'ENV', '2': 'COIL_HI'}, lcsc=L('1N4148W'),
      near=(37, 21))
d.C('C14', '2.2nF', 'ENV', 'GND', lcsc=L('2.2nF'), near=(33, 22))
d.R('R23', '470k', 'ENV', 'GND', lcsc=L('470k'), near=(33, 24))
d.C('C15', '10nF', 'ENV', 'CMP_IN', lcsc=L('10nF'), near=(30, 22))
d.R('R24', '100k', 'CMP_IN', 'VREF', lcsc=L('100k'), near=(27, 22))
# BAT54S: 1 A1, 2 K2, 3 common (K1/A2)
d.add('D8', SOT23, 'BAT54S', {'1': 'GND', '2': '+3V3', '3': 'CMP_IN'}, lcsc=L('BAT54S'),
      near=(27, 25))
# MCP6002: 1 OUTA 2 -INA 3 +INA 4 VSS 5 +INB 6 -INB 7 OUTB 8 VDD
d.add('U10', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 'MCP6002-I/SN',
      {'1': 'RF125_DEMOD', '2': 'VREF', '3': 'CMP_IN', '4': 'GND', '5': 'VREF', '6': 'OUTB',
       '7': 'OUTB', '8': '+3V3'}, lcsc=L('MCP6002'), near=(30, 28))
d.C('C16', '100nF', '+3V3', 'GND', lcsc=L('100nF'), near=(26, 28))
d.R('R25', '100k', '+3V3', 'VREF', lcsc=L('100k'), near=(23, 24))
d.R('R26', '100k', 'VREF', 'GND', lcsc=L('100k'), near=(23, 26))
d.C('C17', '1uF', 'VREF', 'GND', lcsc=L('1uF'), near=(23, 28))

# ============================================================ 4.7 misc
d.add('J6', 'custom:iButton_Contact_D9', 'iButton', {'1': 'ONEWIRE', '2': 'GND'},
      at=(12.0, 39.8), rot=0, smt=False)
d.R('R27', '4.7k', '+3V3', 'ONEWIRE', lcsc=L('4.7k'), near=(17.5, 37))
d.add('D10', 'Diode_SMD:D_SOD-123F', 'SMF5.0A', {'1': 'ONEWIRE', '2': 'GND'},   # 1=K 2=A
      lcsc=L('SMF5.0A'), near=(17.5, 40))

d.R('R28', '1k', 'BUZZER', 'BZ_B', lcsc=L('1k'), near=(50, 20))
d.R('R29', '10k', 'BUZZER', 'GND', lcsc=L('10k'), near=(50, 22))
d.add('Q7', SOT23, 'S8050', {'1': 'BZ_B', '2': 'GND', '3': 'BZ_K'}, lcsc=L('S8050'), near=(52, 24))
# CUI CMT-8504-100-SMT: pads 1/2 = +/-, 3/4 = NC (see report: verify pin-out)
d.add('BZ1', 'Buzzer_Beeper:MagneticBuzzer_CUI_CMT-8504-100-SMT', 'Buzzer 8.5mm',
      {'1': 'VSYS', '2': 'BZ_K', '3': NC, '4': NC}, lcsc=L('CMT-8504'), at=(56.0, 15.0),
      smt=False)
d.add('D11', 'Diode_SMD:D_SOD-123', '1N4148W', {'1': 'VSYS', '2': 'BZ_K'}, lcsc=L('1N4148W'),
      near=(55, 23))

d.R('R30', '1k', 'VIBRO', 'VB_B', lcsc=L('1k'), near=(62, 33))
d.R('R31', '10k', 'VIBRO', 'GND', lcsc=L('10k'), near=(62, 35))
d.add('Q8', SOT23, 'S8050', {'1': 'VB_B', '2': 'GND', '3': 'VB_K'}, lcsc=L('S8050'), near=(63, 37))
d.add('M1', 'Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical', 'Vibro 1027',
      {'1': 'VSYS', '2': 'VB_K'}, at=(57.0, 29.0), rot=90, smt=False,
      labels={'1': '+', '2': 'M', '_off': (0, -2.0, 0.8)})
d.add('D12', 'Diode_SMD:D_SOD-123', '1N4148W', {'1': 'VSYS', '2': 'VB_K'}, lcsc=L('1N4148W'),
      near=(62, 40))

# WS2812B-2020: 1 DOUT 2 GND 3 DIN 4 VDD
d.add('U11', 'LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm', 'WS2812B-2020',
      {'1': NC, '2': 'GND', '3': 'LED_RGB', '4': '+3V3'}, lcsc=L('WS2812B-2020'), near=(66, 17))
d.C('C18', '100nF', '+3V3', 'GND', lcsc=L('100nF'), near=(66, 14))

# microSD push-push, bottom side, card slot at the right edge.
# Molex 104031-0811: 1 DAT2 2 DAT3/CD 3 CMD 4 VDD 5 CLK 6 VSS 7 DAT0 8 DAT1
# 9/10 card-detect switch (NC), 11 shell
d.add('J7', 'Connector_Card:microSD_HC_Molex_104031-0811', 'microSD',
      {'1': 'SD_DAT2', '2': 'SD_DAT3', '3': 'SD_CMD', '4': '+3V3', '5': 'SD_CLK', '6': 'GND',
       '7': 'SD_D0', '8': 'SD_DAT1', '9': NC, '10': NC, '11': 'GND'},
      lcsc=L('104031-0811'), side='B', at=(88.5, 31.0), rot=90, smt=False)
for i, n in enumerate(['SD_CMD', 'SD_D0', 'SD_DAT1', 'SD_DAT2', 'SD_DAT3']):
    d.R(f'R{32 + i}', '10k', '+3V3', n, lcsc=L('10k'), near=(78 + 2.2 * i, 39.5))
d.C('C19', '10uF', '+3V3', 'GND', size='0805', lcsc=L('10uF'), near=(78, 42.5))

# ============================================================ 4.8 expansion J3
J3 = {'1': 'VBUS_5V', '2': '+3V3', '3': 'GND', '4': 'GND', '5': 'SPI_SCK', '6': 'SPI_MOSI',
      '7': 'SPI_MISO', '8': 'EXP_CS', '9': 'I2C_SDA', '10': 'I2C_SCL', '11': 'EXP_TX',
      '12': 'EXP_RX', '13': 'EXP_INT', '14': 'ONEWIRE', '15': 'VBAT', '16': 'GND'}
J3_LBL = {'1': '5V', '2': '3V3', '3': 'G', '4': 'G', '5': 'SCK', '6': 'MOSI', '7': 'MISO',
          '8': 'CS', '9': 'SDA', '10': 'SCL', '11': 'TX', '12': 'RX', '13': 'INT', '14': 'CS2',
          '15': 'BAT', '16': 'G'}
d.add('J3', 'Connector_PinSocket_2.54mm:PinSocket_2x08_P2.54mm_Horizontal', 'EXP 2x8',
      J3, side='B', at=(31.0, 12.6), rot=270, smt=False,
)

# ============================================================ silkscreen
F, B = pcbnew.F_SilkS, pcbnew.B_SilkS
d.texts += [
    ('DIYFLIP v0.1', 47.0, 30.0, 1.2, B, 0),
    ('DIYFLIP v0.1', 22.0, 43.6, 1.0, F, 0),
    ('ON', 6.6, 29.0, 0.8, F, 0),
    ('RST', 7.7, 12.5, 0.8, F, 90),
    ('CHG', 36.0, 28.3, 0.8, F, 0), ('FULL', 39.4, 28.3, 0.8, F, 0),
    # module pin maps printed next to the sockets (bottom side)
    ('CC1101: 1GND 2VCC 3GD0 4CSN', 13.0, 15.2, 0.8, B, 0),
    ('5SCK 6MOSI 7MISO 8GD2', 13.0, 16.3, 0.8, B, 0),
    ('J3 1:5V 3:G 5:SCK 7:MISO 9:SDA 11:TX 13:INT 15:BAT', 40.0, 15.0, 0.8, B, 0),
    ('J3 2:3V3 4:G 6:MOSI 8:CS 10:SCL 12:RX 14:CS2 16:G', 40.0, 16.1, 0.8, B, 0),
    ('BAT', 24.0, 31.5, 0.9, B, 0),
]

# keep the area just inside the right edge in front of the antenna free of copper


# ============================================================ ERC rules
def rules(des, nets):
    e = []
    p = {q.ref: q for q in des.parts}
    if p['Q2'].pads['3'] != 'VBAT' or p['Q2'].pads['2'] != 'VSYS':
        e.append('Q2 orientation wrong (need D=VBAT, S=VSYS)')
    allowed = {'J4', 'C3', 'U2', 'Q1'}
    bad = {r for r, _ in nets['BAT_N']} - allowed
    if bad:
        e.append(f'BAT_N touches {bad} (only J4/C3/U2/Q1 allowed)')
    for pad in ('28', '29', '30'):
        if p['U4'].pads[pad] is not None:
            e.append(f'U4 pad {pad} (IO35-37) must be NC')
    if ('R12', '2') not in nets['BTN_BACK'] or p['R12'].pads['1'] != '+3V3':
        e.append('IO0 pull-up missing')
    if p['R29'].pads != {'1': 'BUZZER', '2': 'GND'}:
        e.append('IO45 pull-down missing')
    if p['R31'].pads != {'1': 'VIBRO', '2': 'GND'}:
        e.append('IO46 pull-down missing')
    return e


if __name__ == '__main__':
    out = os.path.join(ROOT, 'out', 'main')
    os.makedirs(out, exist_ok=True)
    errs, warns, rep = d.erc([rules])
    with open(os.path.join(out, 'erc.txt'), 'w') as f:
        f.write(rep)
    print(f'ERC: {len(errs)} errors, {len(warns)} warnings')
    for x in errs:
        print('  ', x)
    if errs:
        sys.exit(1)
    pcb = os.path.join(HERE, 'main.kicad_pcb')
    with open(os.path.join(ROOT, 'hw', 'tools', 'jlc.kicad_dru')) as f:
        dru = f.read()
    d.build(pcb)
    write_project(os.path.join(HERE, 'main.kicad_pro'), dru)
    import json
    with open(os.path.join(HERE, 'parts.json'), 'w') as f:
        json.dump([{'ref': q.ref, 'value': q.value, 'fp': q.fp, 'lcsc': q.lcsc, 'side': q.side,
                    'smt': q.smt, 'dnp': q.dnp, 'note': q.note} for q in d.parts], f, indent=1)
    print('wrote', pcb)
