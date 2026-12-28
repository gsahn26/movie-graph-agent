# 영화 관계 그래프 에이전트

감독·배우·영화를 그래프로 잇고, 그래프에서 찾은 근거만으로 답하는 데모입니다.

**바로 써 보기:** https://movie-graph-agent-ychlhaua2fwxr4tum6swzn.streamlit.app/

## 실행

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python build_graph.py      # 교안 데이터가 없으면 자동으로 받습니다
.venv/bin/streamlit run app.py       # 과제 데모 (AI 키 없이 동작)
.venv/bin/uvicorn server:app         # 확장 데모: 검색, 3단계 연결, 경로, 질문
```

확장 데모의 질문 답변은 `.env`(`.env.example` 참고)의 설정을 따릅니다. 키가 없으면 로컬 [Ollama](https://ollama.com)를 씁니다.

## 확인

- `check.py`: 확인 문항 8건의 구조 변경 전후 비교 (`output/checks_result.md`)
- `eval_100.py`: 그래프에서 정답을 계산할 수 있는 100문항. 근거를 제대로 읽는지를 재며, 현실 정답률은 아닙니다.
- `measure.py`: 교안 데이터의 누락을 위키백과 정보표와 비교 (`output/accuracy.md`)

## 데이터 출처

- 교안 데이터: https://github.com/88chacha/cinephile-agent-data (저장소에 포함하지 않음)
- 한국어 위키백과 (CC BY-SA): `data/wikipedia*.json`
- 위키데이터 (CC0): `data/wikidata.json`
