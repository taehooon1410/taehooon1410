# DIY Flipper (ESP32-S3) — PCB 제작 명령서 for Claude Code

> 이 파일을 프로젝트 루트에 `CLAUDE.md`(또는 `PCB_BUILD_SPEC.md`)로 두고 Claude Code에게
> "PCB_BUILD_SPEC.md 대로 진행해. 각 Phase 끝날 때마다 결과 보고하고 내 확인 받고 다음 Phase로." 라고 지시하세요.
> 참고 회로도(넷 라벨): https://claude.ai/artifact/HdiafSencihoTv6sGR7CKQ — **이 문서의 넷리스트가 최종본**이며 회로도 페이지와 다르면 이 문서를 따른다.

---

## 0. 최종 산출물

| 파일 | 용도 |
|---|---|
| `hw/main/gen_main.py` | SKiDL 넷리스트 소스 (본체) |
| `hw/main/main.kicad_pcb` | 배치·배선 완료된 본체 PCB |
| `hw/eth/gen_eth.py`, `hw/eth/eth.kicad_pcb` | 이더넷 탭 모듈 |
| `out/<board>/gerber.zip` | JLCPCB 업로드용 거버 + 드릴 |
| `out/<board>/bom_jlc.csv`, `cpl_jlc.csv` | JLCPCB SMT 조립용 (선택) |
| `out/<board>/<board>.step` | Fusion 하우징 설계용 3D |
| `out/<board>/drc.json`, `erc.txt` | 검증 결과 (에러 0이어야 함) |

---

## 1. 환경 세팅 (Debian, 노트북)

```bash
# KiCad 9 (Debian 13 trixie는 기본 저장소, Debian 12는 bookworm-backports)
sudo apt install kicad kicad-footprints kicad-symbols kicad-packages3d
kicad-cli version            # 9.x 확인

# Python (KiCad의 pcbnew 모듈을 쓰려면 시스템 python3 사용)
python3 -c "import pcbnew; print(pcbnew.Version())"
python3 -m pip install --user --break-system-packages skidl kinet2pcb

# 라이브러리 경로 (SKiDL이 KiCad 9 심볼/풋프린트 찾도록)
export KICAD9_SYMBOL_DIR=/usr/share/kicad/symbols
export KICAD9_FOOTPRINT_DIR=/usr/share/kicad/footprints

# 자동배선 Freerouting (Java 21+)
sudo apt install openjdk-21-jre
mkdir -p ~/tools && cd ~/tools
# GitHub freerouting/freerouting 최신 릴리스의 freerouting-*.jar 다운로드

# 거버 확인용
sudo apt install gerbv
```

Claude Code 규칙:
- 라이브러리에 심볼/풋프린트가 없으면 **추측으로 만들지 말고**, 데이터시트 치수로 `hw/lib/custom.pretty` / `custom.kicad_sym`에 만든 뒤 나에게 데이터시트 출처와 함께 보고.
- 모듈(CC1101, PN532, OLED) 핀 순서는 판매처마다 다르다 → **소켓 헤더 + 핀 순서를 실크에 인쇄**, 그리고 내가 산 모듈 사진/링크로 확인 요청.

---

## 2. 보드 사양

| 항목 | 값 |
|---|---|
| 본체 외형 | 95 × 45 mm, 모서리 R3 |
| 층 / 두께 | 2층 FR-4 1.6 mm, 1 oz |
| 최소 트레이스/간격 | 0.2 / 0.2 mm (전원 0.5 mm 이상, VSYS·VBAT 0.8 mm) |
| 비아 | 0.3 drill / 0.6 pad |
| 마감 | HASL lead-free (iButton 접점 쓰려면 ENIG 권장) |
| 실크 | 모든 커넥터 핀 이름, 극성, 버전 `DIYFLIP v0.1` |
| 구멍 | M2 마운트 4개 (모서리 3.5 mm 안쪽) |

JLCPCB 디자인룰을 `.kicad_dru`로 만들어 적용할 것.

---

## 3. 부품 (Ref / 값 / KiCad 풋프린트)

`*` = 라이브러리 확인 필요, 없으면 커스텀 생성. LCSC 번호는 Claude Code가 jlcpcb.com/parts에서 **Basic 부품 우선**으로 찾아서 각 부품 `LCSC` 필드에 채울 것.

### 전원
| Ref | 값 | 풋프린트 |
|---|---|---|
| J1 | USB-C 16P 리셉터클 | Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12 |
| U5 | USBLC6-2SC6 | Package_TO_SOT_SMD:SOT-23-6 |
| U1 | TP4056 | Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm* (ESOP-8) |
| U2 | DW01A | Package_TO_SOT_SMD:SOT-23-6 |
| Q1 | FS8205A | Package_SO:TSSOP-8_4.4x3mm_P0.65mm |
| Q2 | AO3401A | Package_TO_SOT_SMD:SOT-23 |
| D4, D13 | SS14 | Diode_SMD:D_SMA |
| U3 | AP2112K-3.3 | Package_TO_SOT_SMD:SOT-23-5 |
| SW1 | 슬라이드 MSK12C02 | custom* |
| J4 | 배터리 JST-PH 2P | Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal |
| D2, D3 | LED 0603 빨강 / 초록 | LED_SMD:LED_0603_1608Metric |

### MCU / RF
| Ref | 값 | 풋프린트 |
|---|---|---|
| U4 | ESP32-S3-WROOM-1-N16R8 | RF_Module:ESP32-S3-WROOM-1 |
| U6 | CC1101 모듈 E07-M1101D | 소켓 PinSocket 2.54mm* (모듈 핀 배열 확인 후 결정) |
| U7 | PN532 V3 모듈 | PinSocket_1x06_P2.54mm (VCC GND SDA SCL IRQ RSTO 순으로 와이어링) |
| U8 | SH1106 1.3" OLED I2C | PinSocket_1x04_P2.54mm (모듈 핀 순서 확인) |
| U9 | VS1838B / TSOP38238 | PinHeader_1x03_P2.54mm_Vertical (보드 상단 가장자리, 렌즈 바깥) |
| D5, D6 | IR LED 940nm 3mm | LED_THT:LED_D3.0mm_Horizontal_O1.27mm_Z2.0mm (상단 가장자리 바깥 방향) |
| U10 | MCP6002-I/SN | Package_SO:SOIC-8_3.9x4.9mm_P1.27mm |
| U11 | WS2812B-2020 | LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm |
| J5 | 125kHz 코일 패드 | TestPoint 2개 or PinHeader_1x02 (코일은 뒷면 접착) |
| J6 | iButton 접점 | custom* (중앙 패드 Ø3, 링 GND, 하단 가장자리) |
| J7 | microSD 푸시 | Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5* (JLC 재고 부품에 맞출 것) |
| J3 | 확장 2×8 소켓 | Connector_PinSocket_2.54mm:PinSocket_2x08_P2.54mm_Horizontal (상단 가장자리) |

### 트랜지스터·다이오드
| Ref | 값 | 풋프린트 |
|---|---|---|
| Q3, Q4, Q7, Q8 | S8050 (MMBT, SOT-23) | SOT-23 |
| Q5 | S8550 (SOT-23) | SOT-23 |
| Q6 | 2N7002 | SOT-23 |
| D7, D9, D11, D12 | 1N4148W | Diode_SMD:D_SOD-123 |
| D8 | BAT54S | SOT-23 |
| D10 | SMF5.0A | Diode_SMD:D_SOD-123F |

### UI
| Ref | 값 | 풋프린트 |
|---|---|---|
| SW2–SW7 | 택트 UP/DOWN/LEFT/RIGHT/OK/BACK | Button_Switch_SMD:SW_SPST_TL3342 또는 6×6 SMD |
| SW8 | RESET (측면) | 3×4 SMD |
| BZ1 | 패시브 부저 8.5×8.5 SMD | custom* |
| M1 | 1027 진동모터 | 패드 2개 (와이어 납땜) |

### 수동소자 (전부 0603, 10µF 이상은 0805)
R1, R2 5.1k / R3 2.4k / R4, R5 1k / R6 100Ω / R7 1k / R8 100k / R9, R10 100k / R11 10k / R12 10k /
R13, R14 4.7k (DNP 옵션) / R15 1k / R16, R17 22Ω (0805) / R18 100Ω / R19 1k / R20 47Ω (0805) / R21 1k / R22 100k /
R23 470k / R24 100k / R25, R26 100k / R27 4.7k / R28 1k / R29 10k / R30 1k / R31 10k / R32–R36 10k
C1, C2 10µF / C3 100nF / C4, C5 10µF / C6 100nF / C7 1µF / C8 22µF / C9 100nF / C10 10µF / C11 100nF /
C12 4.7µF / C13 4.7nF **C0G 100V** (0805) / C14 2.2nF / C15 10nF / C16 100nF / C17 1µF / C18 100nF / C19 10µF

---

## 4. 넷리스트 (최종본)

형식: `Ref.핀이름 → NET`. 핀 번호는 KiCad 심볼에서 핀 이름으로 찾을 것.

### 4.1 USB / 충전 / 보호
```
J1.VBUS(A4,A9,B4,B9) → VBUS        J1.GND/SHIELD → GND
J1.CC1 → CC1   J1.CC2 → CC2        J1.D+(A6,B6) → USB_DP   J1.D-(A7,B7) → USB_DN   J1.SBU1/2 → NC
R1: CC1–GND    R2: CC2–GND
U5 USBLC6: I/O1(1,6) → USB_DP   I/O2(3,4) → USB_DN   GND(2) → GND   VBUS(5) → VBUS

U1 TP4056: VCC → VBUS  CE → VBUS  TEMP → GND  GND+EP → GND  PROG → PROG
           BAT → VBAT  CHRG → CHG_N  STDBY → FULL_N
R3: PROG–GND      C1: VBUS–GND      C2: VBAT–GND
R4: VBUS–LEDR_A   D2(red): LEDR_A → CHG_N (anode→cathode)
R5: VBUS–LEDG_A   D3(grn): LEDG_A → FULL_N

배터리 보호 (DW01A 표준 회로)
J4.+ → VBAT        J4.− → BAT_N
R6: VBAT–DW_VCC    C3: DW_VCC–BAT_N
U2 DW01A: VCC(5) → DW_VCC  GND(6) → BAT_N  OD(1) → DW_OD  OC(3) → DW_OC  CS(2) → DW_CS  TD(4) → NC
R7: DW_CS–GND
Q1 FS8205A: D(1,8) → FS_D  S1(2,3) → BAT_N  G1(4) → DW_OD  G2(5) → DW_OC  S2(6,7) → GND
(주의: 시스템 GND = 보호회로의 P−. 배터리 −단자는 BAT_N, GND와 직접 연결 금지)
```

### 4.2 파워패스 / 3.3V
```
D4 SS14: A → VBUS, K → VSYS
Q2 AO3401 (P-MOS): D → VBAT   S → VSYS   G → VBUS
   ※ 반드시 Drain=배터리, Source=VSYS. (바디다이오드가 VBAT→VSYS 방향이어야 USB 연결 시 배터리로 역류 안 함)
R8: VBUS–GND (100k, 게이트 풀다운)
SW1: VSYS ↔ VSYS_SW
U3 AP2112K: VIN → VSYS_SW  EN → VSYS_SW  GND → GND  VOUT → +3V3  NC → NC
C4: VSYS_SW–GND   C5: +3V3–GND
R9: VBAT–BAT_ADC  R10: BAT_ADC–GND  C6: BAT_ADC–GND
D13 SS14: A → VBUS, K → VBUS_5V
```

### 4.3 ESP32-S3 (U4)
```
3V3 → +3V3   GND(전부)+EP → GND   EN → EN
IO0 → BTN_BACK     IO1 → BAT_ADC      IO2 → BTN_UP       IO3 → LED_RGB
IO4 → IR_RX        IO5 → IR_TX        IO6 → RF125_CARRIER IO7 → RF125_DEMOD
IO8 → I2C_SDA      IO9 → CC_GDO0      IO10 → CC_CS       IO11 → SPI_MOSI
IO12 → SPI_SCK     IO13 → SPI_MISO    IO14 → EXP_INT     IO15 → RF125_MOD
IO16 → EXP_CS      IO17 → PN532_IRQ   IO18 → I2C_SCL     IO19 → USB_DN
IO20 → USB_DP      IO21 → ONEWIRE     IO38 → SD_CMD      IO39 → SD_CLK
IO40 → SD_D0       IO41 → BTN_DOWN    IO42 → BTN_LEFT    IO47 → BTN_RIGHT
IO48 → BTN_OK      IO45 → BUZZER      IO46 → VIBRO       TXD0(IO43) → EXP_TX
RXD0(IO44) → EXP_RX   나머지 IO → NC (IO26~37은 모듈 내부 플래시/PSRAM, 절대 사용 금지)
R11: +3V3–EN   C7: EN–GND   SW8: EN–GND
C8: +3V3–GND (22µF, 3V3 핀 바로 옆)   C9: +3V3–GND (100nF)
R12: +3V3–BTN_BACK   SW7: BTN_BACK–GND
SW2: BTN_UP–GND  SW3: BTN_DOWN–GND  SW4: BTN_LEFT–GND  SW5: BTN_RIGHT–GND  SW6: BTN_OK–GND
```

### 4.4 CC1101 / PN532 / OLED
```
U6: VCC → +3V3  GND → GND  SI → SPI_MOSI  SCK → SPI_SCK  SO → SPI_MISO  CSN → CC_CS  GDO0 → CC_GDO0  GDO2 → NC
C10: +3V3–GND (U6 옆)   C11: +3V3–GND
U7: VCC → +3V3  GND → GND  SDA → I2C_SDA  SCL → I2C_SCL  IRQ → PN532_IRQ  RSTO → NC
U8: VCC → +3V3  GND → GND  SCL → I2C_SCL  SDA → I2C_SDA
R13: +3V3–I2C_SDA   R14: +3V3–I2C_SCL   (모듈에 풀업 있으면 DNP)
```

### 4.5 IR
```
R15: IR_TX–IR_B    Q3: B → IR_B  E → GND  C → IR_K
D5: A → IR_A1, K → IR_K    R16: VSYS–IR_A1
D6: A → IR_A2, K → IR_K    R17: VSYS–IR_A2
R18: +3V3–IR_VS    C12: IR_VS–GND
U9: VS → IR_VS  GND → GND  OUT → IR_RX
```

### 4.6 125kHz RFID
```
R19: RF125_CARRIER–RF_B
Q4 S8050: B → RF_B  C → VSYS  E → RF_E
Q5 S8550: B → RF_B  C → GND   E → RF_E
R20: RF_E–RF_R     C13 (4.7nF C0G 100V): RF_R–COIL_HI
J5: 1 → COIL_HI, 2 → GND       (코일 345µH: f = 1/(2π√(345µ·4.7n)) ≈ 125kHz)
에뮬레이션 스위치
D9 1N4148W: A → COIL_HI, K → EMU_D      ※ 음의 반주기에 2N7002 바디다이오드가 공진을 클램프하지 않도록 직렬 다이오드 필수
Q6 2N7002: D → EMU_D  S → GND  G → RF_MOD_G
R21: RF125_MOD–RF_MOD_G   R22: RF_MOD_G–GND (100k)
검파
D7 1N4148W: A → COIL_HI, K → ENV
C14: ENV–GND   R23: ENV–GND   C15: ENV–CMP_IN   R24: CMP_IN–VREF
D8 BAT54S: A1 → GND, K2 → +3V3, 공통 → CMP_IN   (입력 클램프)
U10 MCP6002: +INA → CMP_IN  −INA → VREF  OUTA → RF125_DEMOD
             +INB → VREF  −INB → OUTB (미사용 채널 팔로워 처리)  V+ → +3V3  V− → GND
C16: +3V3–GND (U10 옆)
R25: +3V3–VREF   R26: VREF–GND   C17: VREF–GND
```

### 4.7 iButton / 부저 / 진동 / RGB / microSD
```
J6: 중앙 → ONEWIRE, 링 → GND     R27: +3V3–ONEWIRE    D10 SMF5.0A: K → ONEWIRE, A → GND
R28: BUZZER–BZ_B   R29: BUZZER–GND (스트랩 IO45 풀다운, GPIO 쪽에)
Q7: B → BZ_B  E → GND  C → BZ_K     BZ1: VSYS–BZ_K     D11: A → BZ_K, K → VSYS
R30: VIBRO–VB_B    R31: VIBRO–GND (스트랩 IO46 풀다운, GPIO 쪽에)
Q8: B → VB_B  E → GND  C → VB_K     M1: VSYS–VB_K      D12: A → VB_K, K → VSYS
U11 WS2812B: VDD → +3V3  DIN → LED_RGB  GND → GND  DOUT → NC    C18: +3V3–GND
J7 microSD: CLK → SD_CLK  CMD → SD_CMD  DAT0 → SD_D0  DAT1 → SD_DAT1  DAT2 → SD_DAT2
            DAT3/CD → SD_DAT3  VDD → +3V3  VSS → GND  (카드감지 스위치 있으면 NC)
R32–R36: +3V3 – {SD_CMD, SD_D0, SD_DAT1, SD_DAT2, SD_DAT3}    C19: +3V3–GND
```

### 4.8 확장 슬롯 J3 (2×8, 상단)
```
1 VBUS_5V   2 +3V3
3 GND       4 GND
5 SPI_SCK   6 SPI_MOSI
7 SPI_MISO  8 EXP_CS
9 I2C_SDA   10 I2C_SCL
11 EXP_TX   12 EXP_RX
13 EXP_INT  14 ONEWIRE   (확장 모듈의 2번째 CS로도 사용)
15 VBAT     16 GND
```

---

## 5. 배치 (윗면 = 사용자 쪽, 좌표 원점 = 보드 좌상단)

| 영역 | 위치 | 비고 |
|---|---|---|
| OLED (U8) | 앞면 x 4–40 | 모듈을 소켓 높이로 띄워 아래에 소형 SMD 배치 가능 |
| D-pad + OK (SW2–SW6) | 앞면 x 60–86, 중앙 | 십자 배치, 버튼 간 7 mm |
| BACK (SW7) | 앞면 D-pad 오른쪽 아래 | |
| ESP32-S3 (U4) | 뒷면, 오른쪽 끝 | **안테나가 오른쪽 보드 밖으로 돌출**, 안테나 아래 양면 동박·부품 금지 (keep-out 15×7 mm 이상) |
| CC1101 (U6) | 뒷면, 왼쪽 위 | SMA를 왼쪽 위 모서리 바깥 방향으로. ESP 안테나와 최대한 멀리 |
| PN532 (U7) | 뒷면, 왼쪽 (배터리 위에 적층, 안테나 바깥 방향) | 보드와 와이어/헤더로 연결 |
| 125kHz 코일 | 뒷면 중앙 | NFC 코일과 겹치지 않게, 배터리와 페라이트 시트로 분리 |
| USB-C (J1) | 아래쪽 긴 변 중앙 | U5는 J1 바로 옆 |
| 전원부 (U1, U2, Q1, Q2, U3) | J1 근처 아래쪽 | VSYS/VBAT 굵게, 루프 짧게 |
| 확장 J3 | 위쪽 긴 변 중앙, 수평 소켓 | |
| IR (D5, D6, U9) | 위쪽 긴 변 오른쪽, 바깥 방향 | |
| iButton J6 | 아래쪽 긴 변 왼쪽 | |
| microSD (J7) | 오른쪽 짧은 변 아래 (ESP 안테나와 반대 높이) | |
| SW1, SW8 | 왼쪽 짧은 변 | |
| 125kHz 회로 (Q4–Q6, U10 등) | 코일 패드 J5 근처 | |

배치는 `place_main.py`(pcbnew API)로 좌표 지정 후, **반드시 KiCad GUI에서 내가 직접 확인**.

---

## 6. 배선 순서

1. **수동 배선 먼저** (Freerouting에 맡기지 말 것)
   - USB_DP/USB_DN: 90Ω 차동, 길이 맞춤, 비아 없이 J1 → U5 → U4
   - VBUS, VSYS, VBAT, BAT_N, GND 전원 경로 (0.8 mm 이상)
   - COIL_HI 노드 (C13, J5, D7, D9): 짧게, 고전압 → 다른 신호와 0.5 mm 이상 간격
   - CC1101 SPI 및 GDO0: 짧게
2. 나머지는 Freerouting:
```bash
# pcbnew python으로 DSN 내보내기
python3 -c "import pcbnew; b=pcbnew.LoadBoard('main.kicad_pcb'); pcbnew.ExportSpecctraDSN(b,'main.dsn')"
java -jar ~/tools/freerouting-*.jar -de main.dsn -do main.ses -mp 30
python3 -c "import pcbnew; b=pcbnew.LoadBoard('main.kicad_pcb'); pcbnew.ImportSpecctraSES(b,'main.ses'); b.Save('main.kicad_pcb')"
```
3. 양면 GND 플레인 + 스티칭 비아 (5 mm 간격, ESP 안테나 keep-out 제외)
4. 존 다시 채우기 (`ZONE_FILLER`)

---

## 7. 검증 (전부 통과해야 거버 생성)

```bash
# SKiDL ERC (gen_main.py 안에서 ERC() 호출) → erc.txt, 에러 0
kicad-cli pcb drc --severity-error --exit-code-violations --format json -o out/main/drc.json hw/main/main.kicad_pcb
```
체크리스트 (Claude Code가 하나씩 확인 후 표로 보고):
- [ ] 모든 넷이 4장 넷리스트와 일치 (`unconnected` 0)
- [ ] Q2 방향: Drain=VBAT, Source=VSYS
- [ ] 시스템 GND와 BAT_N이 Q1 경유 외에는 연결 안 됨
- [ ] IO26~37 미연결, IO0/3/45/46 풀업/풀다운 위치 맞음
- [ ] ESP 안테나 keep-out에 동박 없음
- [ ] 모듈 소켓 핀 순서 = 실크 표시 = 내가 산 모듈
- [ ] USB-C 풋프린트 핀 매핑 (A6/B6=D+, A7/B7=D−)
- [ ] 3D 뷰에서 부품 간섭, 소켓 높이 확인 → STEP 내보내기
- [ ] gerbv로 거버 각 층 육안 확인

---

## 8. 출력

```bash
B=hw/main/main.kicad_pcb; O=out/main; mkdir -p $O/gerber
kicad-cli pcb export gerbers --layers F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts \
  --subtract-soldermask --no-x2 -o $O/gerber/ $B
kicad-cli pcb export drill --format excellon --excellon-separate-th --generate-map --map-format gerberx2 -o $O/gerber/ $B
(cd $O/gerber && zip -r ../gerber.zip .)
kicad-cli pcb export pos --format csv --units mm --side both -o $O/cpl_raw.csv $B
kicad-cli pcb export step -o $O/main.step $B
```
- `bom_jlc.csv`(Comment, Designator, Footprint, LCSC)와 `cpl_jlc.csv`(Designator, Mid X, Mid Y, Layer, Rotation)는 스크립트로 변환. 회전 보정은 JLC 미리보기에서 확인.
- **SMT 조립은 수동소자·SOT·SOIC만**. ESP32 모듈, CC1101/PN532/OLED 소켓, USB-C, microSD, 택트, 부저, THT 부품은 직접 납땜(또는 JLC 조립 견적을 내게 보고).

---

## 9. 이더넷 탭 모듈 (`hw/eth`, 별도 보드)

- 외형 60 × 40 mm, 2층. 한쪽 긴 변에 RJ45 2개(J1, J2, **자석 없는 일반 잭**), 반대쪽에 2×8 수 헤더 P1(본체 J3와 핀 번호 동일).
- 넷:
```
J1.1/J2.1 → TAP_A+   J1.2/J2.2 → TAP_A-   J1.3/J2.3 → TAP_B+   J1.6/J2.6 → TAP_B-   (4,5,7,8 NC)
T1 HX1198FNL: line ← TAP_A±, chip side → RXA± (CT → RXA_CT)
T2 HX1198FNL: line ← TAP_B±, chip side → RXB± (CT → RXB_CT)
RXA+–RXA_CT 49.9Ω, RXA−–RXA_CT 49.9Ω, RXA_CT–GND 10nF   (B도 동일)
U1 W5500: RXIP/RXIN ← RXA±, TXOP/TXON → NC, SCSn → EXP_CS(P1.8), INTn → EXP_INT(P1.13)
U2 W5500: RXIP/RXIN ← RXB±, TXOP/TXON → NC, SCSn → ONEWIRE(P1.14), INTn → EXP_INT
공통: SCLK/MOSI/MISO → P1.5/6/7, RSTn → ETH_RST (10k 풀업 + 100nF), 전원 +3V3_ETH
U3 ME6211C33: VIN/EN ← VBAT(P1.15), VOUT → +3V3_ETH
U4 24C02: SDA/SCL → P1.9/10, A0–A2 → GND, VCC → +3V3_ETH   (모듈 ID)
```
- W5500 주변(AVDD/VDD 디커플링, TOCAP 4.7µF, 1V2O 10nF, EXRES1 12.4k 1%, 25MHz 크리스탈 + 18pF×2, PMODE, RSVD, LED 핀)은 **W5500 데이터시트 레퍼런스 회로를 그대로** 따른다. TX 쪽만 미연결.
- **HX1198FNL 핀 배치는 반드시 데이터시트로 확인**(line/chip 측 구분).
- J1↔J2 트레이스: 100Ω 차동, 등장, 분기 스텁 최소화.

---

## 10. 주문 (JLCPCB)

1. gerber.zip 업로드 → 2층, 1.6 mm, HASL(무연) 또는 ENIG, 5장
2. (선택) SMT Assembly: Top 또는 Bottom 한쪽만 → bom_jlc.csv / cpl_jlc.csv 업로드 → 미리보기에서 회전·극성(LED, 다이오드, SOT) 확인
3. 주문 전에 최종 확인 사항을 나에게 요약 보고하고 승인받을 것

## 11. 첫 보드 브링업 순서 (문서로 남기기)
1. 전원부만 납땜 → USB 연결 시 VSYS ≈ 4.7V, +3V3 = 3.30V, 충전 LED 확인
2. 배터리 연결 → 보호회로 동작, USB 분리 시 VSYS = VBAT
3. ESP32 납땜 → `esptool.py chip_id`, USB-CDC 콘솔
4. OLED → 버튼 → 부저/진동/RGB → microSD → IR → CC1101 → PN532 → 125kHz 순으로 하나씩
