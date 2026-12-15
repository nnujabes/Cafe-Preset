"""에어컨·환기구 후보를 한 장씩 반영/제외로 정하고 CSV 로 받는 검수 페이지를 만든다.
결과 페이지: 원본/LVIS/에어컨_환기구_검수.html  (사진은 images_nc_box/, ../웹_CC사진/cassette_box/ 를 참조)
받은 CSV 를 원본/LVIS/검수결과_에어컨_환기구.csv 로 두면 make_m3_fixtures_lvis.py 가 '제외'만 뺀다.
"""
import html, json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
R = ROOT / "원본" / "LVIS"
LIC = {1: "CC BY-NC-SA", 2: "CC BY-NC", 3: "CC BY-NC-ND", 6: "CC BY-ND"}
meta = {m["file"]: m for m in json.loads((R / "images_nc.json").read_text(encoding="utf-8"))}
cards = []
ROUND = {"new": 2, "new3": 3}.get(sys.argv[1] if len(sys.argv) > 1 else "", 1)  # 1차: 번호 300 미만, 2차(new): 300~999, 3차(new3): 1000 이상
NEW = ROUND > 1
rd = lambda n: 1 if n < 300 else (2 if n < 1000 else 3)
for p in json.loads((R / "av_picked_nc.json").read_text(encoding="utf-8")):
    if rd(p["no"]) != ROUND:
        continue
    m = meta[p["file"]]
    cards.append({"id": str(p["no"]), "file": p["file"], "kind": "에어컨" if p["cat"] == "aircon" else "환기구",
                  "img": f"images_nc_box/{p['file']}", "lic": LIC[m["license"]]})
for w in ([] if NEW else json.loads((ROOT / "원본" / "웹_CC사진" / "cassette_picked.json").read_text(encoding="utf-8"))):
    cards.append({"id": w["no"], "file": w["file"], "kind": "에어컨(천장 카세트, 웹)", "img": f"../웹_CC사진/cassette_box/{w['file']}",
                  "lic": f"CC {w['license'].upper()} {w['version']}"})
PAGE = r"""<!doctype html><meta charset=utf-8><title>에어컨·환기구 검수</title>
<style>body{font:15px sans-serif;margin:0;background:#f4f4f4}header{position:sticky;top:0;background:#222;color:#fff;padding:10px 14px;z-index:9}
header button{font-size:15px;padding:6px 12px;margin-left:8px}.g{display:flex;flex-wrap:wrap;gap:10px;padding:12px}
.c{width:480px;background:#fff;border:4px solid #2a2;border-radius:6px}.c.x{border-color:#c33;opacity:.55}.c img{width:100%;display:block}
.c div{padding:6px 8px;display:flex;justify-content:space-between;align-items:center}.c button{font-size:15px;padding:6px 14px;margin-left:6px;cursor:pointer}
b{background:#ff0;padding:0 5px}</style>
<header><span id=cnt></span><button onclick="setAll('반영')">전부 반영</button><button onclick="setAll('제외')">전부 제외</button>
<button onclick="dl()" style="background:#fd0">CSV 받기</button><span style="margin-left:12px;font-size:12px">초록=반영, 빨강=제외. 고른 것은 이 브라우저에 저장됩니다. 파랑 박스=에어컨, 빨강 박스=환기구</span></header>
<div class=g id=g></div>
<script>
const C=__CARDS__;const K='av_review_v1';let S={};try{S=JSON.parse(localStorage.getItem(K)||'{}')}catch(e){}
function save(){try{localStorage.setItem(K,JSON.stringify(S))}catch(e){}}
function draw(){const g=document.getElementById('g');g.innerHTML='';let n=0;
for(const c of C){const d=S[c.id]||'반영';if(d=='반영')n++;
const e=document.createElement('div');e.className='c'+(d=='제외'?' x':'');
e.innerHTML=`<img src="${c.img}" loading=lazy><div><span><b>${c.id}</b> ${c.kind} · ${c.lic}</span><span><button onclick="set('${c.id}','반영')">반영</button><button onclick="set('${c.id}','제외')">제외</button></span></div>`;g.appendChild(e)}
document.getElementById('cnt').textContent=`반영 ${n} / 제외 ${C.length-n} / 전체 ${C.length}`}
function set(i,v){S[i]=v;save();draw()}
function setAll(v){for(const c of C)S[c.id]=v;save();draw()}
function dl(){let t='\ufeff번호,종류,파일,결정\n';for(const c of C)t+=`${c.id},${c.kind.replace(/,/g,' ')},${c.file},${S[c.id]||'반영'}\n`;
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:'text/csv'}));a.download='검수결과_에어컨_환기구__FN__.csv';a.click()}
draw();</script>"""
(R / ("에어컨_환기구_검수%d.html" % ROUND if NEW else "에어컨_환기구_검수.html")).write_text(PAGE.replace("__FN__", "_%d" % ROUND if NEW else "").replace("__CARDS__", json.dumps(cards, ensure_ascii=False)), encoding="utf-8")
print(len(cards))
