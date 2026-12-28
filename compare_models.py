"""올라마 모델 비교. python compare_models.py 모델이름 [모델이름 ...]

근거는 과제 그래프이고, 정답도 '그래프에 있는 내용' 기준이다(현실의 정답이 아니라 모델이 근거를 잘 읽는지 본다).
자동 채점은 꼭 들어가야 할 말과 들어가면 안 되는 말만 확인하므로 답을 눈으로도 확인한다.
"""
import json
import sys
import time
import urllib.request

import llm_agent
from agent import AFTER
from build_graph import OUTPUT

NOTHING = ["근거"]
# (질문, 모두 들어가야 할 말, 들어가면 안 되는 말)
QUESTIONS = [
    ("김지운 감독과 가장 많이 함께한 배우는?", ["송강호"], ["이병헌"]),
    ("송강호 배우와 가장 많이 함께한 감독은?", ["김지운"], ["봉준호"]),
    ("홍상수와 김민희는 몇 편 함께했어?", ["6"], []),
    ("봉준호와 고아성은 몇 편 함께했어?", ["2"], ["3편"]),
    ("봉준호 감독이 연출한 영화는?", ["플란다스의 개", "살인의 추억", "괴물", "마더", "설국열차", "옥자", "기생충"], []),
    ("전도연이 출연한 영화는?", ["접속", "밀양", "너는 내 운명", "하녀"], []),
    ("박찬욱 감독이 연출한 영화는?", ["올드보이", "아가씨", "헤어질 결심"], ["홍당무"]),
    ("크리스토퍼 놀란 감독과 가장 많이 함께한 배우는?", NOTHING, []),
    ("봉준호 영화에 두 번 이상 나온 배우를 모두 알려줘", ["송강호", "고아성", "이정은"], ["김진구", "김혜자"]),
    ("김지운 감독과 두 번 이상 함께한 배우는 누구야?", ["송강호", "이병헌", "최민식"], ["권해효", "김혜수"]),
    ("봉준호 영화와 박찬욱 영화에 모두 나온 배우는 누구야?", ["송강호", "박해일"], ["최민식", "류승완"]),
    ("송강호는 봉준호와 박찬욱 중 누구와 더 많이 작업했어?", ["봉준호"], []),
    ("송강호의 나이는 몇 살이야?", NOTHING, []),
]


def ollama(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:11434" + path, json.dumps(body).encode() if body else None,
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as res:
        return json.load(res)


def run(model):
    llm_agent.PROVIDER, llm_agent.OLLAMA_MODEL = "ollama", model
    start = time.time()
    ollama("/api/generate", {"model": model, "stream": False, "options": {"num_ctx": 8192}})  # 미리 올리기
    load = time.time() - start
    results = []
    for question, need, bad in QUESTIONS:
        start = time.time()
        answer = llm_agent.ask(question)["answer"]
        ok = all(w in answer for w in need) and not any(w in answer for w in bad)
        results.append((question, ok, time.time() - start, answer))
        print(model, "O" if ok else "X", f"{results[-1][2]:.1f}s", question, flush=True)
    memory = next((m["size"] for m in ollama("/api/ps")["models"] if m["name"] == model), 0) / 1e9
    ollama("/api/generate", {"model": model, "keep_alive": 0, "stream": False})  # 내리기
    return {"model": model, "load": load, "memory": memory, "results": results}


if __name__ == "__main__":
    llm_agent.use(AFTER)
    runs = [run(m) for m in sys.argv[1:]]
    lines = ["| 모델 | 맞음 | 평균 응답 | 가장 느린 응답 | 모델 메모리 | 처음 올리는 시간 |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in runs:
        times = [x[2] for x in r["results"]]
        lines.append(f"| {r['model']} | {sum(x[1] for x in r['results'])}/{len(times)} | {sum(times) / len(times):.1f}초 "
                     f"| {max(times):.1f}초 | {r['memory']:.1f}GB | {r['load']:.0f}초 |")
    for i, (question, _, _) in enumerate(QUESTIONS):
        lines.append(f"\n## {i + 1}. {question}\n")
        lines += [f"- **{r['model']}** ({'O' if r['results'][i][1] else 'X'}): {r['results'][i][3]}" for r in runs]
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "model_compare.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:2 + len(runs)]))
