from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "세명대학교"
FORMULA_KEY = "SEMYUNG_2027_LIFE_SPORTS_RECORD200_PRACTICAL800"
PDF_PATH = "source_files/pdfs_official/세명대학교/2027_세명대학교_수시모집요강.pdf"
PDF_SHA256 = "d91bac0bf9962edf20b61c662efd4166d7f4d3b69393ffe165a1c6b32bbe2eb9"
ALLOWED_GROUPS = {"국어", "영어", "수학", "사회", "과학", "한국사", "기타"}


def calc_semyung_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls(
            "practical_absent_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            None,
            None,
            None,
            None,
            [],
            FORMULA_KEY,
            _evidence(),
            ["실기고사 결시자는 불합격 처리"],
        )

    selected, average_grade, warnings = _record_subjects(transcript, normalize_category)
    record_score = _record_score(average_grade)
    practical_score = _practical_score(attendance)
    violence_deduction, measure = _school_violence(attendance)
    if measure:
        selected.append({"category": "학교폭력", "subject": f"조치사항 {measure}호 사정총점 감점", "point": -violence_deduction})
    total = max(0.0, _round1(record_score + practical_score - violence_deduction))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        200.0,
        practical_score,
        total,
        average_grade,
        selected,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _record_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> Tuple[List[Dict[str, Any]], float, List[str]]:
    candidates: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for item in transcript:
        if (int(item.grade), int(item.semester)) > (3, 1):
            continue
        group = normalize_category(item.category)
        if group not in ALLOWED_GROUPS:
            continue
        if item.rank_grade is None:
            if item.achievement:
                warnings.append(f"석차등급 없는 과목 미반영: {item.grade}-{item.semester} {item.subject}({item.achievement})")
            continue
        rank_grade = int(item.rank_grade)
        if rank_grade < 1 or rank_grade > 9:
            continue
        if group == "한국사":
            group = "사회"
        candidates.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "converted_grade": rank_grade,
            "point": 220.0 - rank_grade * 20.0,
            "source": "official_best_10_subjects_no_credit_weight",
        })
    candidates.sort(key=lambda x: (x["converted_grade"], int(x["grade"]), int(x["semester"]), str(x["subject"])))
    selected = candidates[:10]
    while len(selected) < 10:
        selected.append({
            "category": "부족과목",
            "subject": f"반영과목 부족 9등급 처리 {len(selected) + 1}",
            "converted_grade": 9,
            "point": 40.0,
            "source": "official_missing_subject_grade9",
        })
    average = _round2(sum(float(item["converted_grade"]) for item in selected) / 10.0)
    return selected, average, warnings


def _record_score(average_grade: float) -> float:
    return _round1(220.0 - average_grade * 20.0)


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _round1(min(800.0, max(0.0, float(attendance["practical_score"]))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _round1(min(800.0, max(0.0, sum(float(v or 0) for v in scores.values()))))
    if isinstance(scores, list):
        return _round1(min(800.0, max(0.0, sum(float(v or 0) for v in scores[:3]))))
    return 800.0


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, int | None]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    if not measures:
        return 0.0, None
    measure = max(measures)
    if measure >= 8:
        return 200.0, measure
    if measure >= 6:
        return 100.0, measure
    if measure >= 4:
        return 50.0, measure
    return 0.0, measure


def _round1(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "입학처 공지 2026-05-29, atchFileId=FILE_000000000239864 fileSn=0, active PDF와 SHA 일치",
        "p.10: 일반전형 생활체육학과 학생부 교과성적 20%(최고 200/최저 20) + 실기고사 80%(최고 800/최저 0), 수능최저 없음",
        "p.13-p.14: 생활체육학과 실기 3개 종목 제자리멀리뛰기, 20m왕복달리기, 농구; 3개 종목 배점의 합계",
        "p.37-p.38: 출석/봉사 등 비교과 미반영, 3학년 1학기까지, 학년별/학기별 비율 없음, 이수단위 미반영",
        "p.37-p.38: 전체 전형 및 모집단위 기본 7개 교과 중 우수 10개 과목, 부족 과목은 9등급 처리, 사회에 한국사 포함, 제2외국어에 한문 포함",
        "p.38: 일반전형 실기/실적위주 생활체육학과 교과성적 = 220 - {(석차등급 x 0.2) x 100}, 소수 첫째 자리 반영",
        "p.42: 학교폭력 1~3호 0점, 4~5호 50점, 6~7호 100점, 8~9호 200점; 동일 사안 다중 조치는 높은 호수만 감점",
    ]
