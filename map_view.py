"""Streamlit 용 관계 지도: 확장 데모(server.py)의 검색과 3단계 연결을 그대로 쓴다. AI 호출은 없다."""
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

import server

COLORS = {"Person": "#5b8def", "Film": "#f59f00", "Award": "#e8c547", "Genre": "#51cf66",
          "Theme": "#cc5de8", "Location": "#a9744f", "Organization": "#868e96"}
TYPES = {"Person": "인물", "Film": "영화", "Award": "상", "Genre": "장르", "Theme": "주제",
         "Location": "배경", "Organization": "제작·배급"}
RELS = {"DIRECTED": "연출", "ACTED_IN": "출연", "WORKED_WITH": "함께 작업", "HAS_GENRE": "장르",
        "HAS_THEME": "주제", "SET_IN": "배경", "PRODUCED_OR_DISTRIBUTED_BY": "제작·배급", "WON_AWARD": "수상"}


def draw(data, center):
    net = Network(height="640px", width="100%", directed=True, bgcolor="#11131a", font_color="#e8e8ea",
                  cdn_resources="in_line")
    for n in data["nodes"]:
        net.add_node(n["id"], label=n["name"], title=TYPES.get(n["type"], n["type"]),
                     color=COLORS.get(n["type"], "#999999"), size=30 if n["id"] == center else 14)
    for e in data["edges"]:
        net.add_edge(e["from"], e["to"], title=RELS.get(e["r"], e["r"]), color="#3d4356")
    net.force_atlas_2based(gravity=-60, spring_length=110)
    fit = ("<script>new ResizeObserver(() => { network.redraw(); network.fit(); })"
           ".observe(document.getElementById('mynetwork'));"
           "network.on('stabilized', () => network.fit());</script></body>")
    return net.generate_html().replace("</body>", fit)


def render():
    left, middle, right = st.columns([3, 1, 2])
    query = left.text_input("영화·배우·감독 검색", "송강호", key="map_query")
    depth = middle.selectbox("단계", [1, 2, 3], index=2)
    size = right.slider("노드 최대", 20, 300, 160, step=10)
    hits = server.search(q=query[:50], kind="all") if query.strip() else []
    if not hits:
        st.info("찾지 못했습니다. 다른 제목이나 이름으로 검색해 주세요.")
        return
    picked = st.selectbox("검색 결과", hits, format_func=lambda n: f"{n['name']} · {TYPES.get(n['type'], n['type'])} "
                                                               f"(관계 {n['links']})")
    data = server.expand(node=picked["id"], awards=False, limit=30, depth=depth, size=size)
    st.caption(f"{depth}단계 연결: 노드 {len(data['nodes'])}개 · 파랑 인물, 주황 영화 · "
               "출처: 한국어 위키백과(CC BY-SA), 위키데이터")
    components.html(draw(data, picked["id"]), height=660)
    with st.expander(f"직접 연결된 관계 {data['total']}개"):
        st.dataframe([{"관계": RELS.get(d["r"], d["r"]), "대상": d["other"], "편수": d["count"]}
                      for d in data["details"]], hide_index=True)
