"""과제 그래프의 감독·출연 관계를 같은 영화의 위키백과 '영화 정보' 틀과 비교한다.

위키백과 정보표도 정답은 아니다(출연은 주요 배우만 적는 경우가 많다).
python measure.py -> output/accuracy.md, output/accuracy_films.csv
"""
import csv
import re
import time
from collections import defaultdict

from build_graph import OUTPUT, film_key, load_triples
from wiki import call, infobox, names


def plain(text):
    return re.sub(r"[\W_]+", "", text).lower()


def fetch(titles):
    """제목 목록의 본문을 {요청한 제목: 본문} 으로. 넘겨주기 문서는 따라간다."""
    out = {}
    for i in range(0, len(titles), 40):
        chunk, cont = titles[i:i + 40], {}
        moved, texts = {}, {}
        while True:
            data = call({"action": "query", "titles": "|".join(chunk), "redirects": 1, "prop": "revisions",
                         "rvprop": "content", "rvslots": "main", **cont})
            query = data.get("query", {})
            for step in query.get("normalized", []) + query.get("redirects", []):
                moved[step["from"]] = step["to"]
            for page in query.get("pages", []):
                if page.get("revisions"):
                    texts[page["title"]] = page["revisions"][0]["slots"]["main"]["content"]
            cont = data.get("continue")
            if not cont:
                break
        for title in chunk:
            end = moved.get(title, title)
            end = moved.get(end, end)
            if end in texts:
                out[title] = texts[end]
        if i % 400 == 0:
            print(f"제목 {i + len(chunk)}/{len(titles)} 받음", flush=True)
        time.sleep(0.3)
    return out


def main():
    graph = defaultdict(lambda: {"DIRECTED": set(), "ACTED_IN": set()})
    for x in load_triples():
        if x["r"] in ("DIRECTED", "ACTED_IN"):
            graph[x["t"]][x["r"]].add(x["h"])

    candidates = {}
    for film in graph:
        short = re.sub(r"\s*\((\d{4}년 )?영화\)$", "", film)
        candidates[film] = list(dict.fromkeys([film, f"{short} (영화)", short]))
    texts = fetch(sorted({t for c in candidates.values() for t in c if "|" not in t}))

    rows, skipped = [], 0
    total = {r: {"wiki": 0, "graph": 0, "both": 0} for r in ("DIRECTED", "ACTED_IN")}
    for film, sides in sorted(graph.items()):
        wiki = None
        for title in candidates[film]:
            box = infobox(texts.get(title, ""))
            found = {"DIRECTED": names(box.get("감독", "")),
                     "ACTED_IN": names(box.get("출연", "") or box.get("주연", ""))}
            # 감독이 겹치는 문서만 같은 영화로 인정한다.
            if {plain(n) for n in found["DIRECTED"]} & {plain(n) for n in sides["DIRECTED"]}:
                wiki = found
                break
        if wiki is None:
            skipped += 1
            continue
        row = {"영화": film}
        for r, label in (("DIRECTED", "감독"), ("ACTED_IN", "출연")):
            if not wiki[r]:
                continue
            w = {plain(n): n for n in wiki[r]}
            g = {plain(n): n for n in sides[r]}
            total[r]["wiki"] += len(w)
            total[r]["graph"] += len(g)
            total[r]["both"] += len(w.keys() & g.keys())
            row[f"{label}_위키"] = len(w)
            row[f"{label}_그래프에 없음"] = ", ".join(w[k] for k in w.keys() - g.keys())
            row[f"{label}_위키에 없음"] = ", ".join(g[k] for k in g.keys() - w.keys())
        rows.append(row)

    lines = [f"비교한 영화 {len(rows)}편 (그래프의 {len(graph)}편 중 위키백과에서 같은 영화를 확인하지 못한 {skipped}편 제외)",
             "", "| 관계 | 위키백과 | 그래프 | 겹침 | 위키백과 것 중 그래프에 있는 비율 | 그래프 것 중 위키백과에도 있는 비율 |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r, label in (("DIRECTED", "감독"), ("ACTED_IN", "출연")):
        t = total[r]
        lines.append(f"| {label} | {t['wiki']} | {t['graph']} | {t['both']} | "
                     f"{t['both'] / max(t['wiki'], 1):.0%} | {t['both'] / max(t['graph'], 1):.0%} |")
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "accuracy.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    fields = ["영화", "감독_위키", "감독_그래프에 없음", "감독_위키에 없음", "출연_위키", "출연_그래프에 없음", "출연_위키에 없음"]
    with open(OUTPUT / "accuracy_films.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
