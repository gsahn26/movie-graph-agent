"""검색할 때 그 자리에서 위키백과 문서를 가져온다. 결과는 data/wikipedia_live.json 에 쌓는다.

검색 한 번에 요청 한 번만 보낸다. 위키백과가 제한하면 바로 알려 주고 다시 두드리지 않는다.
"""
import json

from body import body_cast
from build_graph import ROOT
from wiki import call, parse, rows

CACHE = ROOT / "data" / "wikipedia_live.json"


def search_films(query):
    query = query.replace('"', " ").strip()
    data = call({"action": "query", "generator": "search", "gsrsearch": f'"{query}" hastemplate:"영화 정보"',
                 "gsrlimit": 10, "prop": "revisions", "rvprop": "content", "rvslots": "main"}, tries=1)
    films = []
    for page in sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0)):
        if not page.get("revisions"):
            continue
        title, text = page["title"], page["revisions"][0]["slots"]["main"]["content"]
        film = parse(title, text) or parse(title, text, foreign=True)
        if film:
            film["ACTED_IN"] = film["ACTED_IN"] or body_cast(text)
            films.append(film)
    return rows(films)


def save(new_rows):
    old = json.loads(CACHE.read_text(encoding="utf-8"))["rows"] if CACHE.exists() else []
    merged = list({(r["film"], r["year"], r["r"], r["person"]): r for r in old + new_rows}.values())
    CACHE.write_text(json.dumps({"license": "CC BY-SA, 한국어 위키백과", "rows": merged}, ensure_ascii=False),
                     encoding="utf-8")
