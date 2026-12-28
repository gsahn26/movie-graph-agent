"""데모 화면: streamlit run app.py"""
import streamlit as st
import streamlit.components.v1 as components

import map_view
import theme
from agent import AFTER, BEFORE, ask
from build_graph import counts
from visualize import neighborhood

st.set_page_config(page_title="CINEMA NEXUS", page_icon="🎬", layout="wide")
theme.apply()

tab_map, tab_agent, tab_compare = st.tabs(["관계 지도", "질문하기", "바꾸기 전후 비교"])

with tab_map:
    map_view.render()

with tab_agent:
    question = st.text_input("질문", "김지운 감독과 가장 많이 함께한 배우는?")
    new = st.toggle("바꾼 스키마 사용 (WORKED_WITH)", value=True)
    result = ask(question, new)
    left, right = st.columns([2, 3])
    with left:
        st.subheader("답변")
        st.markdown(result["answer"])
        if result["triples"]:
            st.subheader("조회한 삼중항")
            st.dataframe([{"h": x["h"], "r": x["r"], "t": x["t"], "횟수": x["props"].get("count")}
                          for x in result["triples"]], hide_index=True)
    with right:
        st.subheader("조회한 그래프")
        if result["triples"]:
            shown = result["triples"][:30]
            center = f"Person:{result['people'][0]}"
            components.html(theme.graph_html(theme.from_triples(shown), center, 610), height=620)
            if len(result["triples"]) > 30:
                st.caption(f"{len(result['triples'])}개 중 30개만 그렸습니다.")

with tab_compare:
    start = st.text_input("시작 인물", "김지운")
    b, a = counts(BEFORE), counts(AFTER)
    st.table([{"항목": k, "전": b.get(k, 0), "후": a[k]} for k in a])
    for column, label, triples in zip(st.columns(2), ("바꾸기 전", "바꾼 후"), (BEFORE, AFTER)):
        with column:
            near = neighborhood(triples, start)
            st.subheader(f"{label} (엣지 {len(near)})")
            if near:
                components.html(theme.graph_html(theme.from_triples(near), f"Person:{start}", 610), height=620)
            else:
                st.caption("해당 인물이 없습니다.")
