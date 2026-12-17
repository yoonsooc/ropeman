---
task_category: docs
status: Done
---

# TASK-D3-readme-first-screen

**상태**: Done (2026-12-17 시작, 2026-12-18 PR #185 병합으로 완료)
**우선순위**: P0 후보 (2026-12-17 생성, 마감 2026-12-18 오전. PRD 로드맵 반영은 스프린트 시작 때)
**타입**: Docs
**맥락**: README 첫 화면 점검(2026-12-16, `2bd0a3f` 기준)

## 목표 (Goal)

GitHub에서 저장소를 처음 연 사람이 첫 화면에서 "무엇을 하는 도구이고, 지금 제품이 무엇인가"를 그림 한 장과 한 문단으로 알게 한다.

## 배경

`README.md`(`2bd0a3f`)를 처음 읽는 사람 입장에서 본 문제:

1. 스크린샷이 하나도 없다. 저장소에는 갤러리 썸네일(`static/explore/thumbs/*-light.webp`, `*-dark.webp`)이 이미 있다.
2. 지금 제품인 에이전트 스킬과 `ropeman serve` 설명(위쪽)과, 이전 웹 앱 설명(Overview, Features, AI Modes)이 한 문서에 섞여 있어 무엇이 현재 제품인지 흐리다.
3. Features는 "Four AI modes"(55행), AI Modes 절은 "three AI modes"(109행)라고 서로 다르게 말한다. Bridge mode를 넷째로 세는지가 갈린 것으로 보인다.
4. 차별점 줄이 모두 긴 문장이고 링크가 많아, 처음 보는 사람이 무엇을 하는 도구인지보다 세부를 먼저 읽는다.

## 범위

1. 맨 위: 뷰어 스크린샷 1장(라이트, 다크를 `<picture>`로)과 드릴다운 GIF 1개. 실제 실행 화면으로 새로 찍는다(썸네일은 크기가 작으면 쓰지 않는다).
2. 이어서 한 문단 소개 → 동작 그림(코드 추출 → Ropeman이 폴더를 하위 폴더와 바로 아래 파일로 나누고 에이전트가 각 부분에 이름을 씀 → 결정론 검증기 → 뷰어) → 설치와 첫 실행 → 설계 판단 5줄(각 ADR 링크) → 개발 방식(`docs/HARNESS-EVAL.md`, `.spec/README.md` 링크) → 한계.
3. 웹 앱 설명(Overview, Features, AI Modes)은 "Browser app (earlier version)" 절로 아래에 모은다. AI 모드 수를 한 가지로 맞춘다.
4. 새 이미지 파일은 `docs/images/`(없으면 만든다)에 두고 README에서 상대 경로로 쓴다.

범위 밖: 앱 기능 변경, 영문 외 README 추가, 문서 사이트(D2) 변경.

## 파일

- `README.md`, `README-KO.md`(영문과 같은 구성으로 맞춤)
- `docs/images/` (새 스크린샷, GIF)

## DoD

- [x] README 첫 화면(스크롤 전)에 스크린샷이 보이고, 라이트와 다크 테마에서 각각 맞는 이미지가 나온다 (GitHub 미리보기로 확인)
- [x] 첫 문단만 읽고 "에이전트 스킬이 저장소를 계층 지도로 만들고 검증기가 코드와 대조한다"는 것이 전달된다
- [x] AI 모드 수가 문서 안에서 한 가지다 (`grep -n -i "ai modes" README.md`)
- [x] 모든 상대 링크와 이미지 경로가 열린다 (링크 검사 또는 GitHub 미리보기)
- [x] 이미지 하나가 1MB를 넘지 않는다
- [x] `npm run format:check`, 금지어 검사 hook 통과

## 결과

- PR #185 (2026-12-18 병합). 첫 화면에 `docs/images/viewer-light.png`, `viewer-dark.png`(`<picture>`), 동작 그림(mermaid), `drilldown.gif`(763KB)
- 병합 뒤 main에서 DoD를 다시 확인했다: AI 모드 수는 "three" 하나, 상대 링크와 이미지 경로 누락 0, 이미지 최대 763KB, `prettier --check` 통과
- 범위 2의 동작 그림 설명을 실제 동작에 맞게 고쳤다. 폴더를 나누는 것은 Ropeman이고, 에이전트는 이름과 설명, 핵심 심볼을 쓴다 (리뷰 W1)
