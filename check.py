"""data/checks.csv 의 문항을 바꾸기 전과 후의 에이전트에 넣고 답을 output/answers.md 에 남긴다."""
import csv

from agent import ask
from build_graph import OUTPUT, ROOT

with open(ROOT / "data" / "checks.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

out = []
for r in rows:
    out.append(f"## {r['번호']}. {r['질문']}\n\n기대 결과: {r['기대 결과']}\n")
    for label, new in (("전", False), ("후", True)):
        out.append(f"### 바꾸기 {label}\n\n{ask(r['질문'], new)['answer']}\n")
OUTPUT.mkdir(exist_ok=True)
(OUTPUT / "answers.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
