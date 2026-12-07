# 3D 재료 목록 (C5)

파일은 SSD `D:\cafe-preset\assets\`에 있고, 저장소에는 목록과 코드만 둬요. 가이드: `D:\cafe-preset\plans\20261207_3D재료_만들기_가이드.md`

| 파일 | 내용 |
|---|---|
| `ASSETS.csv` | 받은 질감·모델의 출처·라이선스 (빈 칸 없음, NC 0개) |
| `fetch_materials.py` | 재질 16종 받기 (ambientCG·Poly Haven, CC0, 2K JPG) → `materials\<재질>\` |
| `fetch_models.py` | 가구 모델 받기 (Poly Haven, CC0, glTF 1K) → `models\raw\<자리>\` |
| `style_presets.json` | 스타일 3종 + `recommend` + `mods` 7개 값 초안 (정의표 초안의 바탕, SSD에도 복사) |

## 재질 16종 (12.07 받음, 178MB)

oak·walnut·linen·velvet은 Poly Haven, 나머지는 ambientCG. glass는 질감 없이 값만.
brass는 ambientCG에 황동이 없어서 금색 금속(`Metal048A`)을 쓰고, three.js에서 색을 조금 낮춰요.
웹에 올릴 땐 1K로 줄이는 게 좋아요 (전체 300MB 목표).

## 가구 모델 (21개 중 18개 원본 받음, 맞추기 전)

원본은 `D:\cafe-preset\assets\models\raw\<자리>\` (폴더마다 `source.json`, Sketchfab 것은 `license.txt`도). zip 원본은 `raw\_zips\`.
aw\<자리>\` (폴더마다 `source.json`, Sketchfab 것은 `license.txt`도). zip 원본은 `raw\_zips\`.
라이선스는 넓게 봐요 (비상업 학교 프로젝트, 12.07 혁준). CC BY는 발표 마지막 장에 출처를 넣어요.

| 자리 | 원본 | 출처 | 맞출 것 |
|---|---|---|---|
| seat_single_A | Modern chair (AVILOV) | Sketchfab CC BY | |
| seat_single_B | Bentwood chair (ValeGoG) | Sketchfab CC BY | |
| armchair_A / B | modern_arm_chair_01 / ArmChair_01 | Poly Haven CC0 | |
| sofa_A | Modern Fabric Sofa (Renend Studio) | Sketchfab CC BY | |
| sofa_B | sofa_02 | Poly Haven CC0 | 1.8m → 1.5m |
| bar_stool_A / B | metal_stool_01 / bar_chair_round_01 | Poly Haven CC0 | B는 등받이 없음 |
| table_2_A, table_4_A | Table (Arseniy Kruglov) | Sketchfab CC BY | 같은 원본을 크기만 달리, 질감 31MB → 줄이기 |
| table_2_B | round_wooden_table_01 | Poly Haven CC0 | 지름 1.4m·높이 1.0 → 0.7m·0.72 |
| table_4_B | painted_wooden_table | Poly Haven CC0 | 2.4m → 1.2m |
| bar_table_A | Industrial Table (Elasta Kristya) | Sketchfab CC BY | 높이 1.05로 늘림 |
| shelf_A / B | steel_frame_shelves_01 / vintage_cabinet_01 | Poly Haven CC0 | B는 6.1만 면 → 줄이기 |
| pendant_light_A / B | hanging_industrial_lamp / modern_ceiling_lamp_01 | Poly Haven CC0 | 줄(전선) 잘라 갓 0.4m만 |
| plant | pachira_aquatica_01 | Poly Haven CC0 | 7그루 한 줄 → 1그루만 떼기 |

예비(쓰지 않음): `seat_single_A_ph`(painted_wooden_chair_01), `table_A_ph`(wooden_table_02), `seat_single_A_alt`(Scandinavian Design Chair, CC0).

### 아직 없는 3개 → Blender로 직접

`bar_table_B`(나무 상판 + 두꺼운 다리), `counter`, `showcase`(늘려 쓰는 상자형, 앞면 유리)
