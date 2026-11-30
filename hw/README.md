# DIYFLIP hardware

PCB_BUILD_SPEC.md 를 코드로 구현한 것. 모든 보드 파일은 스크립트로 다시 만들 수 있다.

## 폴더
| 경로 | 내용 |
|---|---|
| `hw/main/gen_main.py` | 본체 넷리스트 + 배치 (넷리스트 = 스펙 4장) |
| `hw/main/main.kicad_pcb` | 본체 PCB (배치·배선·GND 플레인 완료) |
| `hw/eth/gen_eth.py`, `hw/eth/eth.kicad_pcb` | 이더넷 탭 모듈 |
| `hw/lib/custom.pretty` | 커스텀 풋프린트 (ESP32-S3 JLC 버전, iButton 접점, HX1198FNL) — `make_custom.py`로 생성 |
| `hw/tools/` | 생성기(`pcbgen.py`), 자동배선기(`router.py`), GND 플레인(`finish.py`), DRC(`drc.py`), 출력(`export.py`), LCSC 표(`lcsc.py`), JLC 룰(`jlc.kicad_dru`) |
| `out/main`, `out/eth` | 거버/드릴 zip, BOM/CPL, STEP, AutoCAD DXF, PDF, DRC/ERC 결과 |

## AutoCAD에서 열기
| 파일 | AutoCAD에서 | 용도 |
|---|---|---|
| `out/<board>/<board>_autocad.dxf` | `OPEN` (DXF, 단위 mm) | 모든 레이어. DXF 레이어 이름: OUTLINE, TOP_COPPER, BOTTOM_COPPER, TOP_SILK, BOTTOM_SILK, TOP_MASK, BOTTOM_MASK, TOP/BOTTOM_COURTYARD, TOP/BOTTOM_FAB, DRILL |
| `out/<board>/<board>_mech.dxf` | `OPEN` | 외곽 + 구멍 + 부품 외곽선(courtyard/fab)만. 하우징 설계용 |
| `out/<board>/<board>.step` | `IMPORT` (AutoCAD 정식판, LT는 3D 불가) | 3D 보드 + 부품 |
| `out/<board>/dxf/*.dxf` | `OPEN` | 레이어별 개별 DXF |

DWG가 필요하면 DXF를 연 다음 `SAVEAS` → DWG.
좌표: 보드 좌상단 = (0, 0), KiCad 좌표계라 y가 아래로 증가 → DXF에서는 y가 음수 쪽으로 그려진다(위아래 방향은 정상).

## 다시 만들기 (Ubuntu 24.04 / Debian, KiCad 7 이상)
```bash
sudo apt install kicad kicad-footprints kicad-symbols kicad-packages3d
python3 -m pip install --user --break-system-packages numpy scipy pillow numba ezdxf
python3 hw/lib/make_custom.py
python3 hw/main/gen_main.py                                   # 배치 (배선 지움!)
python3 hw/tools/router.py hw/main/main.kicad_pcb hw/main/route.json --passes 2
python3 hw/tools/router.py hw/main/main.kicad_pcb hw/main/route.json --passes 2 --incremental
python3 hw/tools/finish.py hw/main/main.kicad_pcb             # GND 플레인 + 스티칭 비아
python3 hw/tools/drc.py hw/main/main.kicad_pcb out/main/drc.json
python3 hw/tools/export.py hw/main/main.kicad_pcb out/main
```
(eth도 동일하게 `hw/eth/...`)

KiCad 9에서 `main.kicad_pcb`를 열면 자동 변환된다. 열어서 수정해도 되지만 `gen_main.py`를 다시 돌리면 배치·배선이 덮어써진다.
