"""영화 삼중항을 읽고, 감독-배우 WORKED_WITH 관계를 계산해 더한다."""
import csv
import json
import re
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "triples_gpt-5.6-luna.json"
OUTPUT = ROOT / "output"
# 교안 데이터는 저장소에 넣지 않고, 없을 때 원래 배포처에서 받는다.
DATA_URL = "https://raw.githubusercontent.com/88chacha/cinephile-agent-data/main/data/prebuilt/triples_gpt-5.6-luna.json"
FIXES = ROOT / "data" / "fixes.csv"
YEAR_SUFFIX = re.compile(r"\s*\((\d{4}년 )?영화\)$")


def film_key(title):
    """'괴물'과 '괴물 (2006년 영화)', '커밍 아웃'과 '커밍아웃'을 같은 영화로 본다."""
    return YEAR_SUFFIX.sub("", title).replace(" ", "")


def load_triples():
    """바꾸기 전 삼중항. 같은 영화의 다른 표기를 합치고 중복을 없앤다."""
    if not DATA.exists():
        print("교안 데이터를 받습니다:", DATA_URL)
        with urllib.request.urlopen(DATA_URL, timeout=60) as res:
            body = res.read()
        DATA.parent.mkdir(exist_ok=True)
        DATA.write_bytes(body)
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    names = {}
    for x in raw:
        for end in ("h", "t"):
            if x[end + "_type"] == "Film":
                key = film_key(x[end])
                names[key] = min(names.get(key, x[end]), x[end], key=len)
    seen, triples = set(), []
    for x in raw:
        x = dict(x)
        for end in ("h", "t"):
            if x[end + "_type"] == "Film":
                x[end] = names[film_key(x[end])]
        key = (x["h"], x["r"], x["t"], json.dumps(x["props"], sort_keys=True, ensure_ascii=False))
        if key not in seen:
            seen.add(key)
            triples.append(x)
    return apply_fixes(triples)


def apply_fixes(triples):
    """근거를 확인한 누락과 오류만 고친다 (data/fixes.csv). 전후 그래프에 똑같이 적용한다.

    근거는 교안 원문이고, '거미집' 출연만 교안 문서 80개에 없어 위키백과 영화 문서에서 확인했다.
    """
    with open(FIXES, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = (r["h"], r["r"], r["t"])
            found = [x for x in triples if (x["h"], x["r"], x["t"]) == key]
            if r["작업"] == "삭제":
                if not found:
                    raise ValueError(f"삭제할 관계가 없습니다: {key}")
                triples = [x for x in triples if x not in found]
            elif not found:
                triples.append({"h": r["h"], "h_type": r["h_type"], "r": r["r"], "t": r["t"], "t_type": r["t_type"],
                                "props": {}, "source": r["근거 문서"], "origin": "fix"})
    return triples


def worked_with(triples):
    """(감독)-[WORKED_WITH {count, films}]->(배우). 본인이 본인 영화에 나온 경우는 뺀다."""
    directors, actors = defaultdict(set), defaultdict(set)
    for x in triples:
        if x["r"] == "DIRECTED":
            directors[x["t"]].add(x["h"])
        elif x["r"] == "ACTED_IN":
            actors[x["t"]].add(x["h"])
    films = defaultdict(set)
    for film, ds in directors.items():
        for d in ds:
            for a in actors.get(film, ()):
                if d != a:
                    films[(d, a)].add(film)
    return [
        {"h": d, "h_type": "Person", "r": "WORKED_WITH", "t": a, "t_type": "Person",
         "props": {"count": len(f), "films": sorted(f)}, "source": "계산", "origin": "code"}
        for (d, a), f in sorted(films.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]


def counts(triples):
    nodes = {x["h"] for x in triples} | {x["t"] for x in triples}
    return {"노드": len(nodes), "엣지": len(triples), **Counter(x["r"] for x in triples)}


if __name__ == "__main__":
    before = load_triples()
    added = worked_with(before)
    after = before + added
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "triples_after.json").write_text(json.dumps(after, ensure_ascii=False), encoding="utf-8")
    b, a = counts(before), counts(after)
    rows = ["| 항목 | 전 | 후 |", "| --- | ---: | ---: |"]
    rows += [f"| {k} | {b.get(k, 0)} | {a.get(k, 0)} |" for k in a]
    (OUTPUT / "counts.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("\n".join(rows))
    for x in added[:5]:
        print(x["h"], "-", x["t"], x["props"]["count"], x["props"]["films"])
