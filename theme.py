"""SF 관제 화면 느낌의 모양: 화면 CSS 와 빛나는 그래프."""
import json
from pathlib import Path

import pyvis
import streamlit as st

VIS = Path(pyvis.__file__).parent / "templates" / "lib" / "vis-9.1.2"

COLORS = {"Person": "#22d3ee", "Film": "#fbbf24", "Award": "#f472b6", "Genre": "#4ade80",
          "Theme": "#a78bfa", "Location": "#fb923c", "Organization": "#94a3b8"}
TYPES = {"Person": "인물", "Film": "영화", "Award": "상", "Genre": "장르", "Theme": "주제",
         "Location": "배경", "Organization": "제작·배급"}
RELS = {"DIRECTED": "연출", "ACTED_IN": "출연", "WORKED_WITH": "함께 작업", "HAS_GENRE": "장르",
        "HAS_THEME": "주제", "SET_IN": "배경", "PRODUCED_OR_DISTRIBUTED_BY": "제작·배급", "WON_AWARD": "수상"}

CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@600;900&display=swap');
.stApp { background:
  radial-gradient(1px 1px at 20% 30%, #ffffff55 50%, transparent 51%),
  radial-gradient(1px 1px at 70% 65%, #ffffff44 50%, transparent 51%),
  radial-gradient(900px 500px at 85% -10%, #7c3aed33, transparent 70%),
  radial-gradient(800px 500px at -10% 20%, #0891b233, transparent 70%), #05070f;
  background-size: 190px 190px, 270px 270px, auto, auto, auto; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.5rem; max-width: 1400px; }
.hero h1 { font-family: Orbitron, sans-serif; font-weight: 900; letter-spacing: .12em; margin: 0; padding: 0;
  font-size: clamp(1.7rem, 4vw, 2.8rem);
  background: linear-gradient(90deg, #22d3ee, #a78bfa 55%, #f472b6);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
.hero p { color: #7dd3fc; letter-spacing: .25em; font-size: .8rem; margin: .2rem 0 1rem; }
.stTabs [data-baseweb="tab-list"] { gap: .5rem; }
.stTabs [data-baseweb="tab"] { background: #0d1326cc; border: 1px solid #1e3a5f; border-radius: 8px; padding: 0 1.1rem; }
.stTabs [aria-selected="true"] { border-color: #22d3ee; box-shadow: 0 0 14px #22d3ee66; }
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] { display: none; }
iframe { border-radius: 14px; }
</style>"""


def apply():
    st.markdown(CSS + '<div class="hero"><h1>CINEMA NEXUS</h1><p>감독 · 배우 · 영화 관계 관측소</p></div>',
                unsafe_allow_html=True)


def from_triples(triples):
    """과제 탭의 삼중항을 그래프 모양으로 바꾼다."""
    nodes, edges = {}, []
    for x in triples:
        ids = []
        for end in ("h", "t"):
            key = f"{x[end + '_type']}:{x[end]}"
            nodes[key] = {"id": key, "name": x[end], "type": x[end + "_type"]}
            ids.append(key)
        edges.append({"from": ids[0], "to": ids[1], "r": x["r"], "count": x["props"].get("count")})
    return {"nodes": list(nodes.values()), "edges": edges}


PAGE = """<!doctype html><meta charset="utf-8"><style>__CSS__
html,body{margin:0;background:transparent;font-family:system-ui,sans-serif;color:#dbeafe}
#wrap{position:relative;height:__H__px;border:1px solid #1e3a5f;border-radius:14px;overflow:hidden;box-sizing:border-box;
 background:radial-gradient(circle at 50% 50%,#0e1a3a 0,#070b18 55%,#04060d 100%)}
#wrap:before{content:"";position:absolute;inset:0;pointer-events:none;
 background-image:linear-gradient(#22d3ee0d 1px,transparent 1px),linear-gradient(90deg,#22d3ee0d 1px,transparent 1px);
 background-size:44px 44px}
#net{position:absolute;inset:0}
.box{position:absolute;background:#0a1124e6;border:1px solid #22d3ee55;border-radius:10px;padding:8px 12px;font-size:13px}
#legend{left:12px;top:12px;display:flex;gap:12px;flex-wrap:wrap;max-width:70%}
#legend i{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px}
#info{left:12px;bottom:12px;max-width:min(440px,80%);max-height:45%;overflow:auto;line-height:1.6}
#info b{color:#22d3ee;font-size:15px}
#reset{right:12px;top:12px;cursor:pointer;color:#dbeafe}
</style>
<div id="wrap"><div id="net"></div><div id="legend" class="box"></div>
<button id="reset" class="box">⟲ 전체 보기</button><div id="info" class="box">점을 누르면 연결된 것만 밝게 보입니다.</div></div>
<script>__JS__</script>
<script>
const D = __DATA__;
const degree = {};
D.edges.forEach(e => { degree[e.from] = (degree[e.from]||0)+1; degree[e.to] = (degree[e.to]||0)+1; });
function style(n, dim) {
  const c = D.colors[n.type] || "#94a3b8", main = n.id === D.center;
  return {id:n.id, label:n.name, shape:"dot",
    size: main ? 38 : Math.min(26, 11 + Math.sqrt(degree[n.id]||1)*4),
    color:{background: dim ? "#17213a" : c, border: dim ? "#17213a" : (main ? "#ffffff" : c),
           highlight:{background:c, border:"#ffffff"}},
    borderWidth: main ? 4 : 1,
    shadow: dim ? false : {enabled:true, color:c, size: main ? 40 : 16, x:0, y:0},
    font:{color: dim ? "#33415580" : "#eef6ff", size: main ? 28 : 19, strokeWidth:4, strokeColor:"#04060d"}};
}
function line(e, i, on) {
  const w = e.r === "WORKED_WITH";
  return {id:i, from:e.from, to:e.to, width: w ? 1 + (e.count||1) : (on ? 2.2 : 1),
    label: w ? e.count + "편" : (on ? (D.rels[e.r]||e.r) : ""),
    color:{color: on === false ? "#1b2a4a33" : (w ? "#f472b6" : (on ? "#67e8f9" : "#3b82f666")), highlight:"#67e8f9"},
    font:{color:"#bae6fd", size:12, strokeWidth:4, strokeColor:"#04060d"}};
}
const nodes = new vis.DataSet(D.nodes.map(n => style(n))), edges = new vis.DataSet(D.edges.map((e,i) => line(e,i)));
const net = new vis.Network(document.getElementById("net"), {nodes, edges}, {
  edges:{smooth:{type:"continuous"}},
  physics:{solver:"forceAtlas2Based", stabilization:{iterations:300},
    forceAtlas2Based:{gravitationalConstant:-110, springLength:130, avoidOverlap:0.7}},
  interaction:{hover:true}});
net.once("stabilizationIterationsDone", () => { net.setOptions({physics:false}); net.fit(); });
new ResizeObserver(() => { net.redraw(); net.fit(); }).observe(document.getElementById("net"));
const info = document.getElementById("info"), byId = Object.fromEntries(D.nodes.map(n => [n.id, n]));
function focus(id) {
  const near = new Set(id ? [id, ...net.getConnectedNodes(id)] : []);
  nodes.update(D.nodes.map(n => style(n, id && !near.has(n.id))));
  edges.update(D.edges.map((e,i) => line(e, i, id ? e.from === id || e.to === id : undefined)));
  if (!id) { info.textContent = "점을 누르면 연결된 것만 밝게 보입니다."; return; }
  const title = document.createElement("b"), body = document.createElement("div");
  title.textContent = byId[id].name + " · " + (D.types[byId[id].type] || "");
  body.textContent = [...near].filter(x => x !== id).map(x => byId[x].name).join(", ");
  info.replaceChildren(title, body);
  net.fit({nodes:[...near], animation:true});  // 고른 부분을 크게 보여 준다
}
net.on("click", p => focus(p.nodes[0]));
document.getElementById("reset").onclick = () => { focus(); net.unselectAll(); net.fit({animation:true}); };
const legend = document.getElementById("legend");
[...new Set(D.nodes.map(n => n.type))].forEach(t => {
  const s = document.createElement("span"), i = document.createElement("i");
  i.style.background = D.colors[t]; i.style.boxShadow = "0 0 8px " + D.colors[t];
  s.append(i, D.types[t] || t); legend.append(s);
});
</script>"""


def graph_html(data, center=None, height=720):
    payload = json.dumps({**data, "center": center, "colors": COLORS, "types": TYPES, "rels": RELS},
                         ensure_ascii=False).replace("<", "\\u003c")
    page = PAGE.replace("__CSS__", (VIS / "vis-network.css").read_text(encoding="utf-8"))
    page = page.replace("__H__", str(height)).replace("__JS__", (VIS / "vis-network.min.js").read_text(encoding="utf-8"))
    return page.replace("__DATA__", payload)
