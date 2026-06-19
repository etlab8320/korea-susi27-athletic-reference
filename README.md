# Korea SUSI27 Athletic Reference

2027학년도 한국 대학 수시 체대입시 산식 검증용 공개 reference pack입니다.

이 저장소의 목적은 미호, Codex, Claude, MiniMax 같은 검증 에이전트가 같은 원문 자료를 기준으로 체대입시 수시 내신환산 산식을 대조하도록 하는 것입니다.

## Contents

- `pdfs_official/`: 대학별 2027 수시 모집요강 PDF 원본
- `source_texts_clean/`: PDF에서 추출한 학교별 텍스트 정본
- `prompts/`: 체대입시 산식 적대검증 프롬프트
- `audit_reports/`: 현재 검증 상태와 감사 보고서
- `manifest.jsonl`: 파일별 type, school, path, bytes, sha256
- `manifest-summary.json`: 파일 개수와 전체 용량 요약
- `scripts/verify_reference_pack.py`: manifest와 실제 파일의 sha256 검증

## Ground Truth Order

산식 검증 기준 우선순위:

1. PDF 원본 이미지 직접 판독
2. `source_texts_clean/` 텍스트 정본
3. OCR 텍스트 또는 페이지 캡처
4. DB/코드/기존 감사 보고서

텍스트 추출본이 PDF 원문과 충돌하면 PDF 원문이 우선입니다.

## Scope

검증 대상:

- 체육, 스포츠, 운동, 레저, 골프, 건강관리, 재활, 트레이닝 계열
- 체육교육, 특수체육교육, 스포츠의학, 스포츠재활, 운동처방
- 경호/경찰/경비/보안 계열 중 체대입시 실기 또는 체육계열 성격이 있는 모집단위
- 일반 실기, 실기우수자, 체대 관련 학생부교과/비실기 전형
- 농어촌, 지역균형, 기회균형, 기초생활 등은 별도 조건 전형으로 분리 검증

기본 제외:

- 비체대 일반학과
- 비체대 예술 실기
- 체육특기자, 경기실적, 선수 선발, 종목별 대표/전문선수 전형
- 태권도/무도 단독 학과 또는 전공
- 정성평가라 내신환산점수를 자동 산출할 수 없는 학생부종합/서류형 전형

## Usage

```bash
git clone https://github.com/etlab8320/korea-susi27-athletic-reference.git
cd korea-susi27-athletic-reference
python3 scripts/verify_reference_pack.py
```

검증 에이전트에는 `prompts/claude-athletic-only-final-audit-prompt-20260619.md`와 이 저장소 경로를 함께 제공하면 됩니다.

## Excluded Data

이 저장소에는 아래 자료를 넣지 않습니다.

- 학생 생기부 원본 또는 개인정보
- 내부 26수시 합격자 DB
- SQLite 운영/검증 DB
- `.env`, 토큰, 쿠키, 비공개 설정
- 중간 백업 PDF(`previous`, `backup` 이름 포함)

## Notes

PDF 파일은 각 대학 입학처에서 공개한 모집요강을 검증 목적으로 모은 것입니다. 파일별 무결성은 `manifest.jsonl`의 `sha256`으로 확인합니다.
