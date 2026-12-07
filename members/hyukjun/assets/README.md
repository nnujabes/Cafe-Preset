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

## 가구 모델 (21개 중 15개 받음, 원본만)

| 자리 | Poly Haven 원본 | 맞출 것 |
|---|---|---|
| seat_single_A | painted_wooden_chair_01 | |
| armchair_A / B | modern_arm_chair_01 / ArmChair_01 | |
| sofa_B | sofa_02 | 1.8m → 1.5m |
| bar_stool_A / B | metal_stool_01 / bar_chair_round_01 | B는 등받이 없음 |
| table_2_A, table_4_A | wooden_table_02 | 같은 원본을 크기만 달리 |
| table_2_B | round_wooden_table_01 | 지름 1.4m·높이 1.0 → 0.7m·0.72 |
| table_4_B | painted_wooden_table | 2.4m → 1.2m |
| shelf_A / B | steel_frame_shelves_01 / vintage_cabinet_01 | B는 6.1만 면 → 줄이기 |
| pendant_light_A / B | hanging_industrial_lamp / modern_ceiling_lamp_01 | 줄(전선) 잘라 갓 0.4m만 |
| plant | pachira_aquatica_01 | 7그루 한 줄 → 1그루만 떼기, 7.7만 면 |

### 아직 없는 6개

| 자리 | 제안 |
|---|---|
| seat_single_B (벤트우드) | Sketchfab CC BY 후보: "Thonet n°14" (albgonval, 1680면) `sketchfab.com/3d-models/8fadb3165a874c36993a39d4704c897d`, "Bentwood chair" (ValeGoG, 7024면) `.../e76cb526238a493c90255ad4a900f83d`. 받으려면 Sketchfab 로그인 필요 |
| sofa_A (직선 소파) | Sketchfab "Modern Sofa" (3dimentionalben, CC BY, 3.4만 면) `.../ac92f6e97eaa43c4ad6cb8f7c65ac43f`. 없으면 Hunyuan3D |
| bar_table_A / B | Blender에서 직접 (상판 + 다리, 재질은 16종으로) |
| counter, showcase | Blender에서 직접 (늘려 쓰는 상자형, showcase 앞면 유리) |
