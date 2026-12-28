"""바꾸기 전과 후의 그래프를 같은 시작 노드, 반경 1, 같은 노드 상한으로 그린다."""
from pyvis.network import Network

from build_graph import OUTPUT, load_triples, worked_with

COLORS = {"Person": "#4c78a8", "Film": "#f58518", "Award": "#e8c547", "Genre": "#54a24b",
          "Theme": "#b279a2", "Location": "#9d755d", "Organization": "#bab0ac"}
NODE_LIMIT = 200


def draw(triples, highlight=(), height="600px"):
    """삼중항을 pyvis HTML 문자열로 만든다. highlight 에 든 노드는 크게 그린다."""
    net = Network(height=height, width="100%", directed=True, cdn_resources="in_line")
    for x in triples:
        for end in ("h", "t"):
            name, kind = x[end], x[end + "_type"]
            net.add_node(name, label=name, title=kind, color=COLORS.get(kind, "#999999"),
                         size=30 if name in highlight else 15)
        if x["r"] == "WORKED_WITH":
            n = x["props"]["count"]
            net.add_edge(x["h"], x["t"], label=f"WORKED_WITH {n}", title=", ".join(x["props"]["films"]),
                         color="#e45756", width=n * 2)
        else:
            net.add_edge(x["h"], x["t"], title=x["r"], color="#c0c0c0", width=1)
    net.repulsion(node_distance=160, spring_length=140)
    # 탭 안처럼 크기가 늦게 정해지는 곳에서도 전체 그래프가 보이게 맞춘다.
    fit = ("<script>new ResizeObserver(() => { network.redraw(); network.fit(); })"
           ".observe(document.getElementById('mynetwork'));"
           "network.on('stabilized', () => network.fit());</script></body>")
    return net.generate_html().replace("</body>", fit)


def neighborhood(triples, start, limit=NODE_LIMIT):
    """start 에서 반경 1. 상한을 넘으면 함께한 횟수가 큰 관계부터 남긴다."""
    near = [x for x in triples if start in (x["h"], x["t"])]
    near.sort(key=lambda x: (-x["props"].get("count", 0), x["r"], x["h"], x["t"]))
    nodes, kept = {start}, []
    for x in near:
        new = {x["h"], x["t"]} - nodes
        if len(nodes) + len(new) <= limit:
            nodes |= new
            kept.append(x)
    return kept


if __name__ == "__main__":
    before = load_triples()
    after = before + worked_with(before)
    OUTPUT.mkdir(exist_ok=True)
    for name, triples in (("before", before), ("after", after)):
        near = neighborhood(triples, "김지운")
        (OUTPUT / f"{name}.html").write_text(draw(near, {"김지운"}), encoding="utf-8")
        print(name, "엣지", len(near))
