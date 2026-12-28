"""그래프를 조회하는 LangGraph 에이전트. 테스트 데모라서 LLM 은 부르지 않는다."""
import sys
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from build_graph import load_triples, worked_with

BEFORE = load_triples()
AFTER = BEFORE + worked_with(BEFORE)
PEOPLE = {x[e] for x in BEFORE for e in ("h", "t") if x[e + "_type"] == "Person"}


class State(TypedDict, total=False):
    question: str
    use_new_schema: bool
    people: list
    target: str      # 묻는 대상: "배우" 또는 "감독"
    triples: list
    answer: str


def find_start(state: State) -> State:
    """질문에 들어 있는 인물 이름을 긴 것부터 찾는다."""
    q, found = state["question"], []
    for name in sorted(PEOPLE, key=len, reverse=True):
        if len(name) >= 2 and name in q:
            found.append(name)
            q = q.replace(name, " ")
    found.sort(key=state["question"].index)
    actor_at, director_at = state["question"].rfind("배우"), state["question"].rfind("감독")
    target = "" if actor_at == director_at else ("배우" if actor_at > director_at else "감독")
    return {"people": found[:2], "target": target}


def is_combo(state: State) -> bool:
    """콤비를 묻는 질문인지. 아니면 작품 목록을 묻는 것으로 본다."""
    return len(state["people"]) == 2 or "함께" in state["question"] or "콤비" in state["question"]


def retrieve(state: State) -> State:
    people = state["people"]
    if not people:
        return {"triples": []}
    if not is_combo(state):
        # 작품 목록 질문은 스키마와 상관없이 직접 관계를 조회한다.
        q = state["question"]
        wanted = ("DIRECTED",) if "연출" in q else ("ACTED_IN",) if "출연" in q else ("DIRECTED", "ACTED_IN")
        return {"triples": [x for x in BEFORE if x["h"] in people and x["r"] in wanted]}
    if not state["use_new_schema"]:
        # 바꾸기 전: 인물에 직접 붙은 연출·출연 관계만 조회한다.
        return {"triples": [x for x in BEFORE if x["h"] in people and x["r"] in ("DIRECTED", "ACTED_IN")]}
    edges = [x for x in AFTER if x["r"] == "WORKED_WITH"]
    if len(people) == 2:
        return {"triples": [x for x in edges if {x["h"], x["t"]} == set(people)]}
    me = people[0]
    as_director = [x for x in edges if x["h"] == me]
    as_actor = [x for x in edges if x["t"] == me]
    if state["target"] == "배우":
        hit = as_director
    elif state["target"] == "감독":
        hit = as_actor
    else:
        hit = max(as_director, as_actor, key=len)
    return {"triples": sorted(hit, key=lambda x: -x["props"]["count"])}


def answer(state: State) -> State:
    triples, people = state["triples"], state["people"]
    if not is_combo(state):
        films = sorted({x["t"] for x in triples})
        return {"answer": f"{', '.join(people)} 작품 {len(films)}편: {', '.join(films)}"}
    if not state["use_new_schema"]:
        films = ", ".join(sorted({x["t"] for x in triples}))
        return {"answer": f"{', '.join(people)} 관련 작품 {len(triples)}건: {films}\n\n"
                          "직접 연결된 관계만 조회해서, 누구와 몇 편을 함께했는지는 알 수 없습니다."}
    if len(people) == 2:
        x = triples[0]
        return {"answer": f"{x['h']} 감독과 {x['t']} 배우는 {x['props']['count']}편을 함께했습니다: "
                          f"{', '.join(x['props']['films'])}"}
    top = triples[0]["props"]["count"]
    lines = []
    for x in triples[:5]:
        partner = x["t"] if x["h"] == people[0] else x["h"]
        lines.append(f"- {partner}: {x['props']['count']}편 ({', '.join(x['props']['films'])})")
    best = [x["t"] if x["h"] == people[0] else x["h"] for x in triples if x["props"]["count"] == top]
    head = f"{people[0]} 기준으로 가장 많이 함께한 사람은 {', '.join(best[:5])}" + (f" 외 {len(best) - 5}명" if len(best) > 5 else "") + f" ({top}편)입니다."
    return {"answer": head + "\n\n" + "\n".join(lines)}


def no_evidence(state: State) -> State:
    return {"answer": "그래프에서 근거를 찾지 못했습니다. 인물 이름을 확인해 주세요."}


builder = StateGraph(State)
for node in (find_start, retrieve, answer, no_evidence):
    builder.add_node(node.__name__, node)
builder.add_edge(START, "find_start")
builder.add_edge("find_start", "retrieve")
builder.add_conditional_edges("retrieve", lambda s: "answer" if s["triples"] else "no_evidence",
                              ["answer", "no_evidence"])
builder.add_edge("answer", END)
builder.add_edge("no_evidence", END)
agent = builder.compile()


def ask(question, use_new_schema=True):
    return agent.invoke({"question": question, "use_new_schema": use_new_schema})


if __name__ == "__main__":
    questions = sys.argv[1:] or [
        "김지운 감독과 가장 많이 함께한 배우는?",
        "송강호 배우와 가장 많이 함께한 감독은?",
        "홍상수와 김민희는 몇 편 함께했어?",
        "없는사람 감독과 함께한 배우는?",
    ]
    for q in questions:
        for new in (False, True):
            print(f"[{'후' if new else '전'}] {q}\n{ask(q, new)['answer']}\n")
