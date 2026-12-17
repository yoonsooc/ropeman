---
task_category: verification
status: Done
---

# TASK-AG6-w1-1-hybrid-gap

**상태**: Done (2026-12-16, 스프린트 2026-12-16-01, PR #182. 태스크 파일은 2026-12-17에 사후 기록)
**우선순위**: P0 (2026-12-16)
**타입**: Experiment
**맥락**: [`../../../experiments/code-qa-eval/eval/reports/W1.md`](../../../experiments/code-qa-eval/eval/reports/W1.md)의 Next, 선행 [AG1](TASK-AG1-rag-baseline.md)

## 목표 (Goal)

W1에서 하이브리드(RRF)가 벡터 단독을 이기지 못한 이유를 가설이 아니라 측정으로 답한다.

## 배경

W1(95문항 SWE-QA)에서 하이브리드는 Recall@5 0.661, MRR@10 0.862로 벡터(0.683, 0.882)보다 낫지 않았다. W1 보고서의 Next에는 두 가설이 있었다. A: 청크마다 반복되는 라벨(`file:`, `symbol:` 등)이 BM25 통계를 흐린다. B: 정답은 파일 단위인데 채점은 청크 단위라, 같은 파일 청크가 상위를 채우면 다른 정답 파일이 밀린다.

## 범위

1. 실행 전에 가설, 조건(기준선, A, B, A+B), 판정 규칙을 `eval/reports/W1.1.md`에 쓰고 커밋한다(사전 등록).
2. 같은 95문항, 같은 색인, 같은 임베딩, RRF k=60, 후보 20개, 쌍체 부트스트랩(1만 번, seed 0)으로 다시 잰다.
3. 판정은 코드(`verdict`, `explained_by`)로 한다. 색인은 새로 만들지 않는다.

범위 밖: RRF 가중치, 후보 수, 리랭커, 다른 청킹.

## 파일

- `experiments/code-qa-eval/eval/w1_1.py`, `eval/w1_1_posthoc.py`
- `experiments/code-qa-eval/eval/reports/W1.1.md`
- `experiments/code-qa-eval/eval/results/W1.1.jsonl`, `W1.1.runs.jsonl`
- `experiments/code-qa-eval/tests/test_eval.py`

## DoD

- [x] 사전 등록 절이 첫 실행 전에 커밋되어 있다 (`c093296`, 리뷰 반영 `ff4d4c6`)
- [x] 스크립트가 사전 등록 절의 SHA-256, `src/`, `eval/*.py`, 정답 세트, `W1.jsonl`이 HEAD와 같을 때만 돈다
- [x] 기준선이 W1 285행과 모두 같고, 라벨 제거가 벡터 순위를 바꾸지 않는다는 멈춤 검사가 통과한다 (`W1.1.runs.jsonl`, 상태 `ok`)
- [x] 결과와 판정이 `W1.1.md`에 있다: 사전 등록 규칙으로 B가 설명, A는 설명 못 함. 사후 확인(사전 등록 밖으로 표시)에서 하이브리드의 이득은 순위가 아니라 파일 범위로 확인
- [x] 다른 모델 리뷰 (`.spec/reviews/2026-12-16-01-review.md`, 0C/3W/4S, 모두 수정)

## 후속

- 실험 README의 W1 결과 표 아래에 W1.1 결과 링크: `c7d752d`, PR #183 (2026-12-17 병합). DoD 밖의 문서 연결이라 이 태스크의 Done과 따로 본다
- 다음 실험 후보(각각 사전 등록 필요)는 `W1.1.md`의 Next: 같은 파일 수로 비교, 라벨이 BM25를 돕는 이유, 반복되는 `imports:` 줄
