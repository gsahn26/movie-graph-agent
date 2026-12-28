"""Streamlit 용 관계 지도: 확장 데모(server.py)의 검색과 3단계 연결을 그대로 쓴다. AI 호출은 없다."""
import streamlit as st
import streamlit.components.v1 as components

import server
from space import space_html
from theme import RELS, TYPES, graph_html

def render():
    left, middle, right = st.columns([3, 1, 2])
    query = left.text_input("영화·배우·감독 검색", "송강호", key="map_query")
    depth = middle.selectbox("단계", [1, 2, 3], index=2)
    size = right.slider("노드 최대", 20, 250, 130, step=10)
    hits = server.search(q=query[:50], kind="all") if query.strip() else []
    if not hits:
        st.info("찾지 못했습니다. 다른 제목이나 이름으로 검색해 주세요.")
        return
    if hits[0].get("similar"):
        st.info(f"'{query}'과(와) 똑같은 것은 없어 비슷한 이름을 보여 줍니다.")
    picked = st.selectbox("검색 결과", hits, format_func=lambda n: f"{n['name']} · {TYPES.get(n['type'], n['type'])} "
                                                               f"(관계 {n['links']})")
    data = server.expand(node=picked["id"], awards=False, limit=30, depth=depth, size=size)
    view = st.radio("보기", ["3D 우주", "2D 지도"], horizontal=True)
    st.caption(f"{depth}단계 연결: 노드 {len(data['nodes'])}개 · 마우스 휠로 확대, 점을 눌러 강조 · "
               "출처: 한국어 위키백과(CC BY-SA), 위키데이터")
    page = space_html if view == "3D 우주" else graph_html
    components.html(page(data, picked["id"]), height=730)
    with st.expander(f"직접 연결된 관계 {data['total']}개"):
        st.dataframe([{"관계": RELS.get(d["r"], d["r"]), "대상": d["other"], "편수": d["count"]}
                      for d in data["details"]], hide_index=True)
