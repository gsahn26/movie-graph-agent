"""정보표에 출연이 없는 영화를 본문의 '출연' 목록으로 채운다. python body.py [--test 문서제목]

배역명을 배우로 잘못 넣지 않도록, 배우 쪽이 분명한 줄만 읽는다. data/wikipedia.json 을 갱신한다.
"""
import json
import re
import sys
from collections import defaultdict

from build_graph import film_key
from measure import fetch, plain
from wiki import CACHE, infobox, names

HEADING = re.compile(r"^(={2,4})\s*(.*?)\s*\1\s*$", re.M)
CAST_TITLE = re.compile(r"^(주요 ?)?(출연|출연진|등장 ?인물|캐스팅|배역)( ?진| 및 배역)?$")
DUB = re.compile(r"더빙|성우|우리말|한국어판")


def cast_section(text):
    """'== 출연 ==' 아래 본문. 더빙 소제목 아래는 뺀다."""
    heads = list(HEADING.finditer(text))
    for i, head in enumerate(heads):
        if CAST_TITLE.match(head.group(2)):
            level, parts, keep, start = len(head.group(1)), [], True, head.end()
            for sub in heads[i + 1:]:
                if keep:
                    parts.append(text[start:sub.start()])
                if len(sub.group(1)) <= level:
                    return "\n".join(parts)
                keep, start = not DUB.search(sub.group(2)), sub.end()
            if keep:
                parts.append(text[start:])
            return "\n".join(parts)
    return ""


def actor_in(line):
    """'* [[송강호]] : 이정출 역' 또는 '* 이정출 역 - [[송강호]]' 에서 배우 쪽을 고른다."""
    line = re.sub(r"<!--.*?-->|<ref[^>/]*/>|<ref[^>]*>.*?</ref>|\{\{[^{}]*\}\}|'''?", "", line[1:]).strip()
    if DUB.search(line):
        return []
    parts = [p.strip() for p in re.split(r"\s+[-–—]\s*|\s*[–—:]\s+|\s*:\s*", line, maxsplit=1)]
    is_role = lambda s: bool(re.search(r"\s역(\s|$|\()", re.sub(r"\[\[[^\]]*\]\]", "링크", s)))
    if len(parts) == 2:
        first, second = parts
        if is_role(second):
            picked = first
        elif is_role(first):
            picked = second
        elif first.startswith("[["):
            picked = first
        else:
            return []
    elif re.fullmatch(r"\[\[[^\]]+\]\](\s*\([^)]*\))?", line):
        # [[송강호|박강두]] 처럼 배역명으로 보이게 건 링크는 링크 대상(배우)을 쓴다.
        picked = re.sub(r"\[\[([^\]|]*)\|[^\]]*\]\]", r"[[\1]]", line)
    else:
        return []
    found = names(re.sub(r"\s*\(.*$", "", picked) if not picked.startswith("[[") else picked)
    return [n for n in found if not n.endswith("역") and len(n) <= 12][:2]


ANIME = re.compile(r"\[\[분류:[^\]]*애니메이션|장르[^\n]*애니메이션")


def voice_cast(section):
    """애니메이션의 출연 목록은 배역이 먼저 나온다. 일본판 성우 또는 '배역: 원판 성우 / 한국 성우' 의 앞쪽만 읽는다."""
    out = []
    for line in section.split("\n"):
        if not line.startswith("*") or (re.search(r"한국|대한민국|우리말", line) and "/" not in line) or (DUB.search(line) and "일본" not in line):
            continue
        line = re.sub(r"<!--.*?-->|<ref[^>/]*/>|<ref[^>]*>.*?</ref>|\{\{[^{}]*\}\}|'''?", "", line).lstrip("* ")
        found = re.search(r"(?:일본[^:]*성우|^[^:]+)\s*:\s*(.+)$", line)
        if found:
            first = found.group(1).split("/")[0].strip()
            if first.startswith("[[") or (len(first) <= 8 and "일본" in line):
                out += names(first)[:1]
    return out


def body_cast(text):
    if ANIME.search(text):
        return list(dict.fromkeys(voice_cast(cast_section(text))))[:40]
    out = []
    for line in cast_section(text).split("\n"):
        if line.startswith("*") and not line.startswith("**"):
            out += actor_in(line)
    return list(dict.fromkeys(out))[:40]


def main(path=CACHE):
    data = json.loads(path.read_text(encoding="utf-8"))
    films = defaultdict(lambda: {"DIRECTED": [], "ACTED_IN": []})
    for r in data["rows"]:
        films[(r["film"], r["year"])][r["r"]].append(r["person"])
    empty = {k: v for k, v in films.items() if not v["ACTED_IN"]}
    candidates = {}
    for film, year in empty:
        if re.search(r"\(.*영화\)$", film):
            candidates[(film, year)] = [film]
        else:
            candidates[(film, year)] = [t for t in (f"{film} ({year}년 영화)" if year else "", f"{film} (영화)", film) if t]
    print(f"출연이 빈 영화 {len(empty)}편", flush=True)
    texts = fetch(sorted({t for c in candidates.values() for t in c if "|" not in t}))
    added, filled = [], 0
    for key, info in empty.items():
        for title in candidates[key]:
            text = texts.get(title, "")
            directors = names(infobox(text).get("감독", ""))
            # 감독이 겹치는 문서만 같은 영화로 본다.
            if not {plain(n) for n in directors} & {plain(n) for n in info["DIRECTED"]}:
                continue
            cast = body_cast(text)
            if cast:
                filled += 1
                added += [{"film": key[0], "year": key[1], "r": "ACTED_IN", "person": p} for p in cast]
            break
    data["rows"] += added
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"채운 영화 {filled}편, 더한 출연 {len(added)}개")


if __name__ == "__main__":
    if "--test" in sys.argv:
        for title, text in fetch(sys.argv[sys.argv.index("--test") + 1:]).items():
            print(title, body_cast(text))
            print("\n".join(l for l in cast_section(text).split("\n") if l.strip())[:600])
    else:
        main()
