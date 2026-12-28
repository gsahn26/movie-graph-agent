"""그래프 RAG 에이전트. 그래프에서 찾은 사실만 근거로 답한다.

.env 에 ANTHROPIC_API_KEY 가 있으면 Claude, 없으면 로컬 올라마를 쓴다.
LLM_PROVIDER=ollama 로 두면 키가 있어도 올라마만 쓴다.
"""
import json
import os
import re
import sys
import urllib.request
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agent import AFTER
from build_graph import ROOT
from live import demo_triples


def load_env():
    """.env 의 KEY=VALUE 를 환경 변수로 읽는다. 이미 있는 값은 덮지 않는다."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        value = value.strip().strip("\"'")
        if sep and value and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value)


load_env()
PROVIDER = os.environ.get("LLM_PROVIDER") or ("claude" if os.environ.get("ANTHROPIC_API_KEY") else "ollama")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:9b")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")
MODEL = CLAUDE_MODEL if PROVIDER == "claude" else OLLAMA_MODEL
URL = "http://127.0.0.1:11434/api/chat"
LABEL = {"DIRECTED": "연출작", "ACTED_IN": "출연작", "HAS_GENRE": "장르", "HAS_THEME": "주제",
         "SET_IN": "배경", "PRODUCED_OR_DISTRIBUTED_BY": "제작·배급", "WON_AWARD": "수상"}


# 질문에 흔히 쓰는 말과 같은 영화 제목은 이름으로 보지 않는다.
COMMON = {"영화", "감독", "배우", "출연", "함께", "작품", "주연", "가장", "누구", "친구", "우리", "사람"}


def plain(text):
    return re.sub(r"[\W_]+", "", text).lower()


def use(triples):
    """답의 근거로 쓸 그래프를 고른다. 데모는 최신 영화 포함, 확인 문항은 과제 그래프."""
    global TRIPLES, NAMES, ALIASES
    TRIPLES = triples
    NAMES = {x[e]: x[e + "_type"] for x in triples for e in ("h", "t") if x[e + "_type"] in ("Person", "Film")}
    ALIASES = {}
    for name, kind in NAMES.items():
        if kind == "Film" and re.search(r"[,:] ", name):
            sub = plain(re.split(r"[,:] ", name, maxsplit=1)[1])
            if len(sub) >= 5:
                ALIASES[sub] = name
    for name in NAMES:
        if len(plain(name)) >= 2 and name not in COMMON:
            ALIASES[plain(name)] = name



use(demo_triples())
SYSTEM = """너는 영화 관계 그래프를 근거로 답하는 도우미다.
- 아래 [사실]에 있는 내용만 써서 한국어로 간결하게 답한다.
- [사실]로 알 수 없으면 "그래프에 근거가 없습니다"라고 답한다. 네가 아는 지식을 덧붙이지 않는다."""


class State(TypedDict, total=False):
    question: str
    names: list
    triples: list
    facts: str
    answer: str


def find_nodes(state: State) -> State:
    """띄어쓰기·문장 부호가 달라도 찾는다. '광해, 왕이 된 남자'는 '왕이된남자'로도 찾는다."""
    question = plain(state["question"])
    q, found = question, {}
    for alias, name in sorted(ALIASES.items(), key=lambda kv: -len(kv[0])):
        if alias in q:
            found.setdefault(name, question.index(alias))
            q = q.replace(alias, " ")
    return {"names": sorted(found, key=found.get)[:3]}


def shared_actors(found):
    """감독 두 명을 물으면, 두 사람의 영화에 모두 나온 배우를 코드가 계산해 준다."""
    casts = {}
    for name in found:
        films = {x["t"] for x in TRIPLES if x["r"] == "DIRECTED" and x["h"] == name}
        if films:
            casts[name] = {x["h"] for x in TRIPLES if x["r"] == "ACTED_IN" and x["t"] in films} - set(found)
    if len(casts) < 2:
        return []
    both = sorted(set.intersection(*casts.values()))
    who = ", ".join(casts)
    return [f"{who} 감독의 영화에 모두 나온 배우 전체 {len(both)}명: {', '.join(both[:40]) or '없음'}"]


def retrieve(state: State) -> State:
    """찾은 이름마다 직접 관계를 모아, 모델이 읽기 쉬운 문장으로 바꾼다."""
    q, lines, used = state["question"], [], []
    for name in state["names"]:
        near = [x for x in TRIPLES if name in (x["h"], x["t"]) and (x["r"] != "WON_AWARD" or "상" in q)]
        combos = sorted((x for x in near if x["r"] == "WORKED_WITH"), key=lambda x: -x["props"]["count"])
        for x in combos[:10]:
            lines.append(f"{x['h']} 감독과 {x['t']} 배우가 함께한 영화 {x['props']['count']}편: "
                         f"{', '.join(x['props']['films'])}")
        # 세고 거르는 일은 작은 모델이 자주 틀려서 코드가 미리 정리해 준다.
        for role, mine, other, asked in (("감독", "h", "t", "배우"), ("배우", "t", "h", "감독")):
            often = [f"{x[other]}({x['props']['count']}편)" for x in combos
                     if x[mine] == name and x["props"]["count"] >= 2]
            if often:
                lines.append(f"{name} {role}와 두 편 이상 함께한 {asked} 전체 {len(often)}명: {', '.join(often[:30])}")
        groups = {}
        for x in near:
            if x["r"] != "WORKED_WITH":
                other = x["t"] if x["h"] == name else x["h"]
                groups.setdefault((x["r"], x["h"] == name), []).append(other)
        for (r, outgoing), others in groups.items():
            others = sorted(set(others))[:60]
            if outgoing:
                lines.append(f"{name}의 {LABEL[r]} {len(others)}개: {', '.join(others)}")
            else:
                lines.append(f"{name}의 {'감독' if r == 'DIRECTED' else '출연자' if r == 'ACTED_IN' else LABEL[r]}: {', '.join(others)}")
        used += combos[:10] + [x for x in near if x["r"] != "WORKED_WITH"][:20]
    lines += shared_actors(state["names"])
    return {"facts": "\n".join(dict.fromkeys(lines)), "triples": used}


USAGE = []  # (답한 모델, 입력 토큰, 출력 토큰): 비용 확인용


def chat_claude(system, user):
    import anthropic

    response = anthropic.Anthropic().beta.messages.create(
        model=CLAUDE_MODEL, max_tokens=16000, system=system, output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        messages=[{"role": "user", "content": user}])
    USAGE.append((response.model, response.usage.input_tokens, response.usage.output_tokens))
    if response.stop_reason == "refusal":
        return "모델이 이 질문에 답하지 않았습니다."
    return "".join(b.text for b in response.content if b.type == "text").strip()


def chat(system, user):
    if PROVIDER == "claude":
        return chat_claude(system, user)
    body = {"model": OLLAMA_MODEL, "stream": False, "think": False, "options": {"temperature": 0, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as res:
        return json.load(res)["message"]["content"].strip()


def generate(state: State) -> State:
    return {"answer": chat(SYSTEM, f"[사실]\n{state['facts']}\n\n[질문]\n{state['question']}")}


def no_evidence(state: State) -> State:
    return {"answer": "그래프에 근거가 없습니다. 인물이나 영화 이름을 넣어 질문해 주세요."}


builder = StateGraph(State)
for node in (find_nodes, retrieve, generate, no_evidence):
    builder.add_node(node.__name__, node)
builder.add_edge(START, "find_nodes")
builder.add_edge("find_nodes", "retrieve")
builder.add_conditional_edges("retrieve", lambda s: "generate" if s["facts"] else "no_evidence",
                              ["generate", "no_evidence"])
builder.add_edge("generate", END)
builder.add_edge("no_evidence", END)
agent = builder.compile()


def ask(question):
    return agent.invoke({"question": question})


if __name__ == "__main__":
    import csv
    import time

    from build_graph import OUTPUT, ROOT

    questions = sys.argv[1:]
    run_checks = not questions
    if run_checks:
        use(AFTER)
        with open(ROOT / "data" / "checks.csv", encoding="utf-8") as f:
            questions = [r["질문"] for r in csv.DictReader(f)]
    out = []
    for q in questions:
        start = time.time()
        answer = ask(q)["answer"]
        out.append(f"## {q}\n\n{answer}\n\n({time.time() - start:.1f}초)\n")
        print(out[-1], flush=True)
    if run_checks:
        OUTPUT.mkdir(exist_ok=True)
        (OUTPUT / "answers_llm.md").write_text(f"모델: {MODEL}\n\n" + "\n".join(out), encoding="utf-8")
