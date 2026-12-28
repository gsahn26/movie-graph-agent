"""고도화 데모 서버: 검색, 노드 확장, 연결 경로, 질문. uvicorn server:app"""
import re
import threading
import unicodedata
from collections import Counter, defaultdict, deque
from difflib import SequenceMatcher
from pathlib import Path

import pyvis
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import live_wiki
import llm_agent
from agent import ask
from build_graph import ROOT, worked_with
from live import merge

VIS = Path(pyvis.__file__).parent / "templates" / "lib" / "vis-9.1.2"
PRIORITY = {"WORKED_WITH": 0, "DIRECTED": 1, "ACTED_IN": 2, "HAS_GENRE": 3, "HAS_THEME": 4,
            "SET_IN": 5, "PRODUCED_OR_DISTRIBUTED_BY": 6, "WON_AWARD": 7}


def node_id(x, end):
    return f"{x[end + '_type']}:{x[end]}"


def index_nodes(triples):
    nodes, adj = {}, defaultdict(list)
    for x in triples:
        for end in ("h", "t"):
            nodes[node_id(x, end)] = {"id": node_id(x, end), "name": x[end], "type": x[end + "_type"]}
        adj[node_id(x, "h")].append(x)
        adj[node_id(x, "t")].append(x)
    return nodes, adj


NODES, ADJ = index_nodes(llm_agent.TRIPLES)
FETCHING = threading.Lock()


def edge(x):
    return {"from": node_id(x, "h"), "to": node_id(x, "t"), "r": x["r"],
            "count": x["props"].get("count"), "films": x["props"].get("films")}


def graph(triples, extra_ids=()):
    edges = {(e["from"], e["r"], e["to"]): e for e in map(edge, triples)}
    ids = set(extra_ids) | {e[k] for e in edges.values() for k in ("from", "to")}
    return {"nodes": [NODES[i] for i in ids], "edges": list(edges.values())}


def require(node):
    if node not in NODES:
        raise HTTPException(404, "없는 노드입니다.")


app = FastAPI()
app.mount("/vis", StaticFiles(directory=VIS), name="vis")


@app.get("/")
def index():
    return FileResponse(ROOT / "web" / "index.html")


def plain(text):
    """띄어쓰기와 문장 부호를 빼고 비교한다."""
    return re.sub(r"[\W_]+", "", text).lower()


ROLES = {"actor": "ACTED_IN", "director": "DIRECTED"}
FUZZY = {"nodes": None}


def jamo(text):
    """한글을 자모로 풀어서, 모음 하나만 틀려도 대부분 같게 본다."""
    return unicodedata.normalize("NFD", plain(text))


def similar(q, fits, limit):
    """오타를 허용해 비슷한 이름을 찾는다. 글자가 겹치는 것만 추려서 비교한다."""
    if FUZZY["nodes"] is not NODES:  # 그래프가 바뀌면 색인을 다시 만든다
        chars = defaultdict(list)
        for i, n in NODES.items():
            for c in set(plain(n["name"])):
                chars[c].append(i)
        FUZZY.update(nodes=NODES, chars=chars)
    shared = Counter(i for c in set(q) for i in FUZZY["chars"].get(c, ()))
    need, target, scored = max(1, len(set(q)) - 2), jamo(q), []
    for i, count in shared.items():
        n = NODES[i]
        if count < need or n["type"] not in ("Person", "Film") or abs(len(plain(n["name"])) - len(q)) > 3 or not fits(n):
            continue
        score = SequenceMatcher(None, target, jamo(n["name"]), autojunk=False).ratio()
        if score >= 0.75:
            scored.append((-score, -len(ADJ[i]), n["name"], n))
    return [x[3] for x in sorted(scored, key=lambda x: x[:3])[:limit]]


@app.get("/api/search")
def search(q: str = Query(max_length=50), kind: str = Query("all", pattern="^(all|film|actor|director)$")):
    q = plain(q)
    if not q:
        return []

    def fits(n):
        if kind == "all":
            return True
        if kind == "film":
            return n["type"] == "Film"
        return n["type"] == "Person" and any(x["r"] == ROLES[kind] and x["h"] == n["name"] for x in ADJ[n["id"]])

    hits = [n for n in NODES.values() if q in plain(n["name"]) and fits(n)]
    hits.sort(key=lambda n: (plain(n["name"]) != q, n["type"] not in ("Person", "Film"),
                             -len(ADJ[n["id"]])))
    out = [{**n, "links": len(ADJ[n["id"]])} for n in hits[:20]]
    # 그대로 일치하는 것이 거의 없으면 비슷한 이름을 덧붙이고, 그렇다고 표시한다.
    if len(out) < 5 and len(q) >= 2:
        found = {n["id"] for n in out}
        out += [{**n, "links": len(ADJ[n["id"]]), "similar": True}
                for n in similar(q, fits, 10) if n["id"] not in found]
    return out


@app.get("/api/fetch")
def fetch_from_wiki(q: str = Query(min_length=2, max_length=50)):
    """검색어로 위키백과를 바로 찾아 그래프에 더한다."""
    global NODES, ADJ
    with FETCHING:
        try:
            new_rows = live_wiki.search_films(q)
        except Exception as error:
            print("위키백과 조회 실패:", type(error).__name__, error)
            raise HTTPException(503, "위키백과가 지금 요청을 받지 않습니다. 잠시 뒤 다시 시도해 주세요.")
        base = [x for x in llm_agent.TRIPLES if x["r"] != "WORKED_WITH"]
        merged = merge(base, new_rows)
        added = len(merged) - len(base)
        if added:
            live_wiki.save(new_rows)
            triples = merged + worked_with(merged)
            llm_agent.use(triples)
            NODES, ADJ = index_nodes(triples)
    return {"added": added, "films": sorted({r["film"] for r in new_rows})}


CAST = ("DIRECTED", "ACTED_IN")


def other_end(x, node):
    return node_id(x, "t") if node_id(x, "h") == node else node_id(x, "h")


def hops(node, first, depth, max_nodes, per_node=8):
    """1단계 이웃에서 depth 단계까지 뻗는다.

    너무 커지지 않게 노드 하나당 per_node 개, 전체 max_nodes 개까지만 담는다.
    인물과 영화에서만 뻗고(장르 같은 큰 묶음에서 뻗으면 끝이 없다), 영화에는 장르를 2개까지 붙인다.
    """
    seen = {node} | {node_id(x, end) for x in first for end in ("h", "t")}
    frontier, out = seen - {node}, []
    for level in range(2, depth + 1):
        # 마지막 단계에도 자리가 남도록 남은 자리를 단계 수로 나눠 쓴다.
        budget = len(seen) + (max_nodes - len(seen)) // (depth - level + 1)
        queues = []
        for mid in sorted(frontier, key=lambda n: -len(ADJ[n])):
            if NODES[mid]["type"] not in ("Person", "Film"):
                continue
            cast = sorted((x for x in ADJ[mid] if x["r"] in CAST),
                          key=lambda x: (-len(ADJ[other_end(x, mid)]), other_end(x, mid)))
            genre = [x for x in ADJ[mid] if x["r"] == "HAS_GENRE"][:2]
            queues.append((mid, cast[:per_node] + genre))
        found = set()
        # 한 노드가 자리를 다 쓰지 않게 돌아가며 하나씩 담는다.
        for turn in range(per_node + 2):
            for mid, items in queues:
                if turn >= len(items):
                    continue
                x = items[turn]
                nxt = other_end(x, mid)
                if nxt not in seen:
                    if len(seen) >= budget:
                        continue
                    seen.add(nxt)
                    found.add(nxt)
                out.append(x)
        frontier = found
    return out


@app.get("/api/expand")
def expand(node: str = Query(max_length=200), awards: bool = False, limit: int = Query(30, ge=1, le=200),
           depth: int = Query(1, ge=1, le=3), size: int = Query(160, ge=10, le=400)):
    require(node)
    triples = [x for x in ADJ[node] if awards or x["r"] != "WON_AWARD"]
    triples.sort(key=lambda x: (PRIORITY.get(x["r"], 9), -x["props"].get("count", 0), x["h"], x["t"]))
    # 배역만 다른 같은 관계는 한 번만 보여 준다.
    triples = list({(x["h"], x["r"], x["t"]): x for x in triples}.values())
    shown = triples[:limit]
    if depth >= 2:
        # 2단계 이상은 영화를 거쳐 사람이 이어지는 모양으로 그린다. 함께 작업 선은 겹치므로 뺀다.
        shown = [x for x in triples if x["r"] != "WORKED_WITH"][:min(limit, size - 1)]
        shown += hops(node, shown, depth, size)
    return {**graph(shown, [node]), "node": NODES[node], "total": len(triples),
            "details": [{"r": x["r"], "other": x["t"] if node_id(x, "h") == node else x["h"],
                         "count": x["props"].get("count")} for x in triples]}


@app.get("/api/path")
def path(a: str = Query(max_length=200), b: str = Query(max_length=200)):
    """영화의 연출·출연 관계만 따라가는 최단 경로."""
    require(a)
    require(b)
    prev, queue = {a: None}, deque([a])
    while queue and b not in prev:
        cur = queue.popleft()
        for x in ADJ[cur]:
            if x["r"] not in ("ACTED_IN", "DIRECTED"):
                continue
            nxt = node_id(x, "t") if node_id(x, "h") == cur else node_id(x, "h")
            if nxt not in prev:
                prev[nxt] = (cur, x)
                queue.append(nxt)
    if b not in prev:
        return {"found": False}
    steps, order, cur = [], [b], b
    while prev[cur]:
        cur, x = prev[cur]
        steps.append(x)
        order.append(cur)
    return {"found": True, **graph(steps, [a]), "names": [NODES[i]["name"] for i in reversed(order)]}


@app.get("/api/ask")
def question(q: str = Query(max_length=200)):
    try:
        result = llm_agent.ask(q)
        source = llm_agent.MODEL
    except Exception as error:  # 모델이 꺼져 있거나 키가 틀려도 데모는 계속 동작하게 한다.
        print("LLM 호출 실패:", type(error).__name__, error)
        result = ask(q)
        source = "규칙 기반 (AI 연결 실패)"
    triples = result.get("triples", [])[:30]
    return {"answer": result["answer"], "source": source, **graph(triples)}
