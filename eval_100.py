"""과제 그래프에서 정답을 코드로 계산할 수 있는 100문항을 만들어 채점한다.

python eval_100.py --list   문항만 만들어 본다 (호출 없음)
python eval_100.py          .env 의 모델로 실행 -> output/eval_100.md, eval_100.csv
정답은 '그래프에 있는 내용' 기준이다. 현실의 정답이 아니라 답변이 근거를 제대로 읽는지를 잰다.
"""
import csv
import random
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import llm_agent
from agent import AFTER
from build_graph import OUTPUT

PRICE = {"claude-opus-5-6": (4, 20)}  # 100만 토큰당 달러 (입력, 출력)


def plain(text):
    return re.sub(r"[\W_]+", "", text).lower()


def make_questions():
    rng = random.Random(7)
    directed, acted, directors, cast = (defaultdict(set) for _ in range(4))
    for x in AFTER:
        if x["r"] == "DIRECTED":
            directed[x["h"]].add(x["t"])
            directors[x["t"]].add(x["h"])
        elif x["r"] == "ACTED_IN":
            acted[x["h"]].add(x["t"])
            cast[x["t"]].add(x["h"])
    pairs = {(x["h"], x["t"]): x["props"]["count"] for x in AFTER if x["r"] == "WORKED_WITH"}
    films = set(directors) | set(cast)
    person = lambda n: n not in films and len(plain(n)) >= 2

    def pick(items, n):
        items = sorted(items)
        return rng.sample(items, min(n, len(items)))

    out = []

    def add(kind, question, need):
        out.append({"kind": kind, "q": question, "need": sorted(need)})

    tops = []
    for d in directed:
        counts = sorted(((c, a) for (h, a), c in pairs.items() if h == d), reverse=True)
        if counts and counts[0][0] >= 2 and (len(counts) == 1 or counts[1][0] < counts[0][0]) and person(d):
            tops.append((d, counts[0][1]))
    for d, a in pick(tops, 15):
        add("가장 많이 함께한 배우", f"{d} 감독과 가장 많이 함께한 배우는 누구야?", [a])

    often = [p for p in pairs if pairs[p] >= 2 and person(p[0]) and person(p[1])]
    once = [p for p in pairs if pairs[p] == 1 and person(p[0]) and person(p[1])]
    for d, a in pick(often, 14) + pick(once, 6):
        add("함께한 편수", f"{d} 감독과 {a} 배우는 몇 편 함께했어?", [str(pairs[(d, a)])])

    for d in pick([d for d in directed if 2 <= len(directed[d]) <= 15 and person(d)], 15):
        add("감독의 연출작", f"{d} 감독이 연출한 영화를 모두 알려줘", directed[d])
    for a in pick([a for a in acted if 2 <= len(acted[a]) <= 15 and person(a) and a not in directed], 15):
        add("배우의 출연작", f"{a} 배우가 출연한 영화를 모두 알려줘", acted[a])

    titled = [f for f in films if len(plain(f)) >= 3]
    for f in pick([f for f in titled if directors[f]], 10):
        add("영화의 감독", f"영화 '{f}'의 감독은 누구야?", directors[f])
    for f in pick([f for f in titled if 2 <= len(cast[f]) <= 12], 10):
        add("영화의 출연진", f"영화 '{f}'에 출연한 배우를 모두 알려줘", cast[f])

    many = []
    for d in directed:
        names = [a for (h, a), c in pairs.items() if h == d and c >= 2]
        if 2 <= len(names) <= 8 and person(d):
            many.append(d)
    for d in pick(many, 5):
        add("두 편 이상 함께한 배우", f"{d} 감독과 두 편 이상 함께한 배우를 모두 알려줘",
            [a for (h, a), c in pairs.items() if h == d and c >= 2])

    # 그래프에 없는 것: 모른다고 해야 맞다.
    for name in ["크리스토퍼 놀란", "스티븐 스필버그", "미야자키 하야오", "쿠엔틴 타란티노"]:
        add("근거 없음", f"{name} 감독이 연출한 영화는?", [])
    known = pick([d for d in directed if len(directed[d]) >= 3 and person(d)], 6)
    for d, ask in zip(known, ["의 나이는 몇 살이야?", "의 고향은 어디야?", "의 키는 얼마야?"] * 2):
        add("근거 없음", d + ask, [])
    for d in pick([d for d in directed if person(d) and d not in known], 100 - len(out)):
        add("근거 없음", f"{d} 감독 영화의 총 관객 수는 몇 명이야?", [])
    return out


def grade(item, answer):
    """맞으면 빈 문자열, 틀리면 이유."""
    if item["kind"] == "근거 없음":
        return "" if "근거" in answer else "모른다고 하지 않음"
    if "그래프에 근거가 없" in answer and len(answer) < 80:
        return "근거가 있는데 모른다고 함"
    if item["kind"] == "함께한 편수":
        n = item["need"][0]
        counted = re.search(rf"(?<!\d){n}\s*(편|개)|^\**{n}(?!\d)", answer)
        return "" if counted else f"편수가 {n}이 아님"
    missing = [w for w in item["need"] if plain(w) not in plain(answer)]
    return f"빠짐: {', '.join(missing)}" if missing else ""


def run(item):
    start = time.time()
    try:
        answer = llm_agent.ask(item["q"])["answer"]
        reason = grade(item, answer)
    except Exception as error:  # 호출 실패도 틀림으로 남겨 보이게 한다
        answer, reason = "", f"호출 실패: {type(error).__name__}"
    return {**item, "answer": answer, "reason": reason, "seconds": time.time() - start}


if __name__ == "__main__":
    questions = make_questions()
    if "--list" in sys.argv:
        print(len(questions), Counter(q["kind"] for q in questions))
        for q in questions[::9]:
            print(q["q"], q["need"][:4])
        sys.exit()
    llm_agent.use(AFTER)
    # 내 컴퓨터 모델은 한 번에 하나씩 물어야 응답 시간이 왜곡되지 않는다.
    with ThreadPoolExecutor(4 if llm_agent.PROVIDER == "claude" else 1) as pool:
        results = list(pool.map(run, questions))

    by_kind = defaultdict(list)
    for r in results:
        by_kind[r["kind"]].append(not r["reason"])
    used = llm_agent.USAGE
    tokens_in, tokens_out = sum(u[1] for u in used), sum(u[2] for u in used)
    price = PRICE.get(llm_agent.MODEL)
    cost = f", 약 {tokens_in * price[0] / 1e6 + tokens_out * price[1] / 1e6:.2f}달러" if price else ""
    models = ", ".join(f"{m} {n}건" for m, n in Counter(u[0] for u in used).items())
    lines = [f"# {llm_agent.MODEL} {len(results)}문항: {sum(not r['reason'] for r in results)}개 맞음 (자동 채점)",
             "", f"- 모델 호출 {len(used)}번 ({models}), 입력 {tokens_in} / 출력 {tokens_out} 토큰{cost}",
             f"- 평균 응답 {sum(r['seconds'] for r in results) / len(results):.1f}초",
             "", "| 종류 | 맞음 |", "| --- | ---: |"]
    lines += [f"| {k} | {sum(v)}/{len(v)} |" for k, v in by_kind.items()]
    lines += ["", "## 틀린 문항"]
    lines += [f"\n**{r['q']}** ({r['reason']})\n\n{r['answer']}" for r in results if r["reason"]]
    OUTPUT.mkdir(exist_ok=True)
    name = "eval_100" if llm_agent.PROVIDER == "claude" else "eval_100_" + llm_agent.MODEL.replace(":", "_")
    (OUTPUT / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(OUTPUT / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["종류", "질문", "정답", "답변", "채점", "초"])
        writer.writerows([r["kind"], r["q"], " | ".join(r["need"]), r["answer"], r["reason"] or "맞음",
                          f"{r['seconds']:.1f}"] for r in results)
    print("\n".join(lines))
