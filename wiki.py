"""한국어 위키백과의 '영화 정보' 틀에서 한국 영화의 감독·출연을 모은다. 가입과 키가 필요 없다.

python wiki.py            -> data/wikipedia.json 갱신
python wiki.py --foreign  -> data/wikipedia_foreign.json (한국이 아닌 영화)
python wiki.py --sample   -> 앞의 일부만 받아 파싱 결과를 본다
본문은 CC BY-SA 라서 화면에 출처를 표시한다. 데모에만 쓴다.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from build_graph import ROOT, film_key

CACHE = ROOT / "data" / "wikipedia.json"
API = "https://ko.wikipedia.org/w/api.php"
TEMPLATE = "틀:영화 정보"


def call(params, tries=6):
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": 2, "maxlag": 5})
    req = urllib.request.Request(url, headers={"User-Agent": "movie-graph-demo/1.0 (student project)"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                data = json.load(res)
            if data.get("error", {}).get("code") != "maxlag":
                return data
        except urllib.error.HTTPError as error:
            if error.code not in (429, 503):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass  # 끊긴 연결은 다시 시도한다
        if attempt + 1 == tries:
            break
        print(f"위키백과 응답 지연, 다시 시도 {attempt + 1}", flush=True)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("위키백과가 응답을 미룹니다. 잠시 뒤 다시 실행해 주세요.")


def pages(limit=None):
    """'영화 정보' 틀을 쓰는 문서를 (제목, 본문) 으로 돌려준다. 50건씩 받는다."""
    params = {"action": "query", "generator": "embeddedin", "geititle": TEMPLATE, "geinamespace": 0,
              "geilimit": 50, "prop": "revisions", "rvprop": "content", "rvslots": "main"}
    cont, count = {}, 0
    while True:
        data = call({**params, **cont})
        for page in data.get("query", {}).get("pages", []):
            if page.get("revisions"):
                count += 1
                yield page["title"], page["revisions"][0]["slots"]["main"]["content"]
        cont = data.get("continue")
        if not cont or (limit and count >= limit):
            return
        time.sleep(0.3)


def infobox(text):
    """영화 정보 틀의 항목을 {이름: 값} 으로. 중첩 괄호 안의 | 는 구분자로 보지 않는다."""
    start = re.search(r"\{\{\s*영화 ?정보", text)
    if not start:
        return {}
    text = re.sub(r"<!--.*?-->|<ref[^>/]*/>|<ref[^>]*>.*?</ref>", "", text[start.start():], flags=re.S)
    depth, parts, last, i = 0, [], 2, 0
    while i < len(text):
        two = text[i:i + 2]
        if two in ("{{", "[["):
            depth, i = depth + 1, i + 2
            continue
        if two in ("}}", "]]"):
            depth, i = depth - 1, i + 2
            if depth == 0:
                parts.append(text[last:i - 2])
                break
            continue
        if text[i] == "|" and depth == 1:
            parts.append(text[last:i])
            last = i + 1
        i += 1
    fields = {}
    for part in parts[1:]:
        key, sep, value = part.partition("=")
        if sep:
            fields[key.strip()] = value.strip()
    return fields


def names(value):
    """'[[송강호]]<br />[[이병헌 (배우)|이병헌]]' -> ['송강호', '이병헌']"""
    value = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", value)
    value = re.sub(r"\[\[([^\]]*)\]\]", r"\1", value)
    value = re.sub(r"\{\{\s*(plainlist|unbulleted list|ubl|flatlist|hlist|plain list|단순 ?목록|목록)\s*\|", "\n", value,
                   flags=re.I)
    value = re.sub(r"<br\s*/?>|[,·、/|]|\n\s*\*", "\n", value)
    value = re.sub(r"\{\{[^{}\n]*\}\}|\{\{|\}\}|<[^>]+>|'''?|\([^)]*\)", "", value)
    out = []
    for line in value.split("\n"):
        name = line.strip(" *:;\t")
        name = re.sub(r"\s*(등|외)$", "", name)
        if 2 <= len(name) <= 20 and not re.search(r"[=\[\]{}:]|^\d|그 외|특별출연|우정출연|참조|참고|^단순 ?목록$", name):
            out.append(name)
    return out


def parse(title, text, foreign=False):
    box = infobox(text)
    country = box.get("국가", "") + box.get("나라", "")
    korean = "한민국" in country or "{{KOR" in country or "한국" in country
    if korean == foreign:
        return None
    directors = names(box.get("감독", ""))
    cast = names(box.get("출연", "") or box.get("주연", ""))[:40]
    if foreign and not cast:
        from body import body_cast  # 순환 참조를 피한다
        cast = body_cast(text)
    if not directors and not cast:
        return None
    year = re.search(r"(19|20)\d\d", title + " " + box.get("개봉일", "") + box.get("개봉", ""))
    return {"title": title, "year": year.group(0) if year else "", "DIRECTED": directors, "ACTED_IN": cast}


def rows(films):
    """live.merge 가 받는 모양으로 바꾼다. 제목이 겹치는 다른 영화는 문서 제목을 그대로 둔다."""
    out, used = [], set()
    for f in films:
        short = re.sub(r"\s*\([^()]*영화[^()]*\)$", "", f["title"])
        name = f["title"] if film_key(short) in used else short
        used.add(film_key(short))
        for r in ("DIRECTED", "ACTED_IN"):
            out += [{"film": name, "year": f["year"], "r": r, "person": p} for p in dict.fromkeys(f[r])]
    return out


if __name__ == "__main__":
    sample = "--sample" in sys.argv
    foreign = "--foreign" in sys.argv
    out, label = (CACHE.with_name("wikipedia_foreign.json"), "외국 영화") if foreign else (CACHE, "한국 영화")
    films, seen = [], 0
    for title, text in pages(150 if sample else None):
        seen += 1
        film = parse(title, text, foreign)
        if film:
            films.append(film)
        if seen % 1000 == 0:
            print(f"문서 {seen}건 확인, {label} {len(films)}편", flush=True)
    result = rows(films)
    print(f"문서 {seen}건, {label} {len(films)}편, 관계 {len(result)}개")
    if sample:
        for f in films[:6]:
            print(f)
    else:
        if len(films) < 100:
            raise SystemExit("결과가 너무 적어 저장하지 않습니다.")
        out.write_text(json.dumps({"fetched": date.today().isoformat(), "license": "CC BY-SA, 한국어 위키백과",
                                    "rows": result}, ensure_ascii=False), encoding="utf-8")
