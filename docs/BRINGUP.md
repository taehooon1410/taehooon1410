# DIYFLIP v0.1 — 첫 보드 브링업 절차

준비물: 랩 전원(전류 제한), 멀티미터, USB-C 케이블(전류계 동글 있으면 좋음), 1S LiPo(보호회로 없는 셀도 OK — 보드에 DW01A 보호회로 있음), 오실로스코프(125 kHz 확인용, 선택).

> 각 단계에서 **전류가 비정상적으로 크면 즉시 전원 차단**. 다음 단계로 넘어가기 전에 측정값을 아래 표에 기록.

## 0. 납땜 전 육안 검사
- [ ] 쇼트 체크: VBUS–GND, VSYS–GND, VBAT–GND, +3V3–GND, BAT_N–GND 저항 측정. 모두 수 kΩ 이상이어야 함
  (VBUS–GND는 R8 100k, BAT_ADC 분압 때문에 VBAT–GND 약 200k 근처가 정상)
- [ ] JLC 조립 부품 극성: D2/D3(LED), D4/D13(SS14), D7/D9/D11/D12(1N4148W), D10(SMF5.0A), U1~U3, U5, U10, U11 방향

## 1. 전원부만 (U1 TP4056, U2 DW01A, Q1, Q2, D4, U3, SW1)
JLC가 SMT를 해 왔다면 이미 실장됨. USB-C(J1), SW1을 손납땜.
| 측정 | 조건 | 기대값 | 결과 |
|---|---|---|---|
| VBUS | USB 연결 | 5.0 V | |
| VSYS | USB 연결, 배터리 없음 | ≈ 4.6–4.75 V (5 V − SS14 Vf) | |
| +3V3 | SW1 ON | 3.30 V ±2 % | |
| +3V3 | SW1 OFF | 0 V | |
| 빨강 LED(D2) | 배터리 없음 | 깜빡이거나 꺼짐(TP4056 정상 동작) | |
| 무부하 전류 | USB | < 5 mA | |

## 2. 배터리 연결 (J4: 1번 = +, 2번 = −. **셀 커넥터 극성 꼭 확인** — 판매처마다 반대인 경우가 있음)
| 측정 | 조건 | 기대값 | 결과 |
|---|---|---|---|
| VBAT | 배터리만 | 셀 전압 | |
| VSYS | USB 분리 | ≈ VBAT (Q2 AO3401 ON, 드롭 < 50 mV) | |
| VSYS | USB 연결 | ≈ 4.7 V, 배터리로 역류 없음 | |
| 충전 | USB 연결 | 빨강 LED 켜짐, 충전전류 ≈ 500 mA (R3 2.4k) | |
| 보호 | J4 출력 순간 단락(P−) 테스트는 생략 권장 | — | |
| BAT_ADC | | VBAT / 2 | |

## 3. ESP32-S3 (U4, 뒷면)
1. U4 납땜 → C8/C9가 3V3 핀 근처에 붙어 있는지 확인
2. USB 연결 후 BACK(=IO0) 버튼 누른 채 RESET → 다운로드 모드
3. `esptool.py --chip esp32s3 chip_id` / `esptool.py flash_id` (16 MB 플래시 확인)
4. USB-CDC 콘솔 펌웨어(Arduino "USB CDC On Boot: Enabled")로 hello world
- 부팅 안 될 때: IO45(R29) / IO46(R31) 풀다운 확인, EN 상승(R11/C7) 확인

## 4. 주변장치 — 하나씩 추가하면서 확인
| 순서 | 대상 | 확인 방법 |
|---|---|---|
| 1 | OLED (U8) | I2C 스캔 0x3C, 화면 출력. **모듈 핀 순서가 실크(VCC GND SCL SDA)와 같은지 먼저 확인** |
| 2 | 버튼 SW2–SW7 | IO2/41/42/47/48/0 LOW 읽힘 |
| 3 | 부저 BZ1 / 진동 M1 / RGB U11 | 2–4 kHz PWM, IO46 HIGH, WS2812 데이터. ※ WS2812B-2020은 데이터시트상 VDD 3.7 V 이상 — 3.3 V에서 색이 어둡거나 동작이 불안정하면 VSYS 급전으로 패치 |
| 4 | microSD (J7) | SDMMC 1-bit 모드(CLK IO39, CMD IO38, D0 IO40) 마운트 |
| 5 | IR (D5/D6, U9) | 리모컨 수신 디코드, 송신은 폰 카메라로 IR LED 발광 확인 |
| 6 | CC1101 (U6) | SPI로 PARTNUM=0x00, VERSION=0x14 읽기. **모듈 핀 순서 = 실크(1 GND 2 VCC 3 GDO0 4 CSN 5 SCK 6 MOSI 7 MISO 8 GDO2)** |
| 7 | PN532 (U7) | 모듈 DIP 스위치 I2C 모드, 주소 0x24, 펌웨어 버전 읽기 |
| 8 | 125 kHz | IO6에 125 kHz PWM → 코일 양단(COIL_HI) 공진 파형 수십 Vpp 확인. EM4100 카드 근접 시 RF125_DEMOD(IO7)에 Manchester 파형 |
| 9 | iButton (J6) | DS1990 터치 시 1-Wire 리셋 프레즌스 펄스 |

## 5. 이더넷 탭 모듈 (hw/eth)
1. P1을 본체 J3에 연결, +3V3_ETH = 3.3 V 확인 (VBAT에서 ME6211로 생성)
2. 24C02 I2C 주소 0x50 응답
3. W5500 #1(CS = EXP_CS/IO16), #2(CS = ONEWIRE/IO21) VERSIONR = 0x04 읽기
4. J1–J2 사이에 정상 링크(PC–스위치)를 연결하고 링크가 유지되는지 먼저 확인한 다음 수신 테스트
