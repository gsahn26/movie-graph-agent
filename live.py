"""위키데이터에서 최근 한국 영화의 감독·배우를 받아 데모 그래프에 더한다. 가입과 키가 필요 없다.

python live.py  -> data/wikidata.json 갱신
과제의 전후 비교와 확인 문항에는 쓰지 않는다(결과가 날마다 달라지지 않도록).
"""
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date

from build_graph import ROOT, film_key, load_triples, worked_with

CACHE = ROOT / "data" / "wikidata.json"
WIKI = ROOT / "data" / "wikipedia.json"
FOREIGN = ROOT / "data" / "wikipedia_foreign.json"
ON_DEMAND = ROOT / "data" / "wikipedia_live.json"
SINCE = "2023-01-01"
QUERY = """
SELECT ?film ?filmLabel (MIN(?d) AS ?date) ?role ?personLabel WHERE {
  ?film wdt:P31 wd:Q11424; wdt:P495 wd:Q884; wdt:P577 ?d.
  { ?film wdt:P57 ?person. BIND("DIRECTED" AS ?role) } UNION { ?film wdt:P161 ?person. BIND("ACTED_IN" AS ?role) }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "ko". }
}
GROUP BY ?film ?filmLabel ?role ?personLabel
HAVING(MIN(?d) >= "%sT00:00:00Z"^^<http://www.w3.org/2001/XMLSchema#dateTime>)
""" % SINCE


def fetch():
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": QUERY, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": "movie-graph-demo/1.0 (student project)"})
    with urllib.request.urlopen(req, timeout=90) as res:
        rows = json.load(res)["results"]["bindings"]
    out = []
    for r in rows:
        film, person = r["filmLabel"]["value"], r["personLabel"]["value"]
        # 한국어 이름이 없으면 Q123 같은 번호가 오므로 버린다.
        if re.fullmatch(r"Q\d+", film) or re.fullmatch(r"Q\d+", person):
            continue
        out.append({"film": film, "year": r["date"]["value"][:4], "r": r["role"]["value"], "person": person})
    return out


def merge(base, rows):
    """기존 삼중항에 최신 영화를 더한다. 제목이 같아도 감독이 다르면 연도를 붙여 다른 영화로 본다."""
    titles = {film_key(x["t"]).casefold(): x["t"] for x in base if x["t_type"] == "Film"}
    directors = defaultdict(set)
    for x in base:
        if x["r"] == "DIRECTED":
            directors[x["t"]].add(x["h"])
    new_directors = defaultdict(set)
    for r in rows:
        if r["r"] == "DIRECTED":
            new_directors[(r["film"], r["year"])].add(r["person"])

    seen = {(x["h"], x["r"], x["t"]) for x in base}
    added = []
    for r in rows:
        title = titles.get(film_key(r["film"]).casefold())
        if title is None:
            title = r["film"]
        # 양쪽 다 감독이 있는데 겹치지 않을 때만 다른 영화로 본다.
        elif (directors[title] and new_directors[(r["film"], r["year"])]
              and not directors[title] & new_directors[(r["film"], r["year"])]):
            title = f"{r['film']} ({r['year']})"
        key = (r["person"], r["r"], title)
        if key not in seen:
            seen.add(key)
            added.append({"h": r["person"], "h_type": "Person", "r": r["r"], "t": title, "t_type": "Film",
                          "props": {}, "source": "위키데이터", "origin": "wikidata"})
    return base + added


def demo_triples():
    """데모용: 기존 그래프 + 위키데이터(받아 둔 파일이 있을 때) + WORKED_WITH."""
    base = load_triples()
    for cache in (WIKI, FOREIGN, ON_DEMAND, CACHE):
        if cache.exists():
            base = merge(base, json.loads(cache.read_text(encoding="utf-8"))["rows"])
    return base + worked_with(base)


if __name__ == "__main__":
    rows = fetch()
    if not rows:
        raise SystemExit("받은 결과가 없어 기존 파일을 그대로 둡니다.")
    CACHE.write_text(json.dumps({"fetched": date.today().isoformat(), "since": SINCE, "rows": rows},
                                ensure_ascii=False), encoding="utf-8")
    films = {(r["film"], r["year"]) for r in rows}
    print(f"영화 {len(films)}편, 관계 {len(rows)}개")
    for year in sorted({y for _, y in films}):
        print(year, sum(y == year for _, y in films), "편")
    before, after = load_triples(), demo_triples()
    print("기존", len(before), "-> 데모", len(after))
