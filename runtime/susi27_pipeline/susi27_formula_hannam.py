#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한남대학교 2027 수시 스포츠과학과 실기전형 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "한남대학교"
FORMULA_KEY = "HANNAM_2027_SPORTS_PRACTICAL_RECORD400_PRACTICAL600"
PDF_PATH = "source_files/pdfs_official/한남대학교/2027_한남대학교_수시모집요강.pdf"
PDF_SHA256 = "993500a581b512470aed3fc70e200373b9048887a5a5d4322d2a45c0dd9c326c"
OFFICIAL_URL = "https://ibsi.hnu.kr"
ALLOWED_GROUPS = {"국어", "수학", "영어", "사회", "과학", "한국사"}
GRADE_POINTS_400 = {1: 400, 2: 384, 3: 368, 4: 352, 5: 328, 6: 304, 7: 280, 8: 256, 9: 232}
CAREER_TO_GRADE = {"B": 3, "C": 5}
VIOLENCE_DEDUCTIONS = {1: 50, 2: 50, 3: 50, 4: 100, 5: 100, 6: 150, 7: 150, 8: 200, 9: 200}


def calc_hannam_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    include_grade3_semester2 = bool(
        attendance.get("is_graduate") or attendance.get("include_grade3_semester2")
    )
    selected, warnings = _record_subjects(
        transcript,
        normalize_category,
        include_grade3_semester2=include_grade3_semester2,
    )
    if not selected:
        return result_cls(
            "missing_record_subjects",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            400.0,
            600.0,
            None,
            None,
            [],
            FORMULA_KEY,
            _evidence(),
            ["예체능 반영교과 석차등급/성취도 과목이 없어 산출 불가"],
        )

    record_score = _round2(_weighted_average(selected, "point"))
    avg_grade = _round2(_weighted_average(selected, "converted_grade"))
    practical_score = _practical_score(attendance)
    violence_deduction = _school_violence_deduction(attendance)
    if violence_deduction:
        selected.append({"category": "학교폭력", "subject": "최고 호수 감점", "point": -violence_deduction})
    total = _round2(max(0.0, record_score + practical_score - violence_deduction))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        400.0,
        practical_score,
        total,
        avg_grade,
        selected,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _record_subjects(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
    include_grade3_semester2: bool = False,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    regular_rows: List[Dict[str, Any]] = []
    career_rows: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for item in transcript:
        if not _include_semester(item, include_grade3_semester2):
            continue
        group = _group(item, normalize_category)
        if group not in ALLOWED_GROUPS:
            continue
        converted_grade = _converted_grade(item)
        if converted_grade not in GRADE_POINTS_400:
            warnings.append(f"{getattr(item, 'subject', '')} 환산 가능 석차등급/성취도 없음")
            continue
        row = _subject_row(item, group, converted_grade)
        if _is_career_subject(item):
            career_rows.append(row)
        else:
            regular_rows.append(row)

    regular_rows.sort(key=_subject_sort_key)
    career_rows.sort(key=_subject_sort_key)
    rows = regular_rows + career_rows[:3]
    rows.sort(key=lambda row: (-row["point"], -row["credit"], row["grade"], row["semester"], row["subject"]))
    return rows[:10], warnings


def _subject_sort_key(row: Dict[str, Any]) -> Tuple[float, float, int, int, str]:
    return (-row["point"], -row["credit"], row["grade"], row["semester"], row["subject"])


def _is_career_subject(item: Any) -> bool:
    course_type = str(
        getattr(item, "course_type", None)
        or getattr(item, "과목유형", None)
        or getattr(item, "과목구분", None)
        or ""
    )
    if "진로" in course_type:
        return True
    return _to_int(getattr(item, "rank_grade", None)) is None and bool(
        str(getattr(item, "achievement", "") or "").strip()
    )


def _converted_grade(item: Any) -> int | None:
    rank_grade = _to_int(getattr(item, "rank_grade", None))
    if rank_grade in GRADE_POINTS_400:
        return rank_grade
    achievement = str(getattr(item, "achievement", "") or "").strip().upper()
    if achievement == "A":
        distribution = _to_float_or_none(getattr(item, "a_distribution", None))
        if distribution is None:
            distribution = _to_float_or_none(getattr(item, "achievement_distribution_a", None))
        return 2 if distribution is not None and distribution >= 40 else 1
    return CAREER_TO_GRADE.get(achievement)


def _subject_row(item: Any, group: str, converted_grade: int) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 0), 0.0),
        "converted_grade": converted_grade,
        "point": GRADE_POINTS_400[converted_grade],
    }


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return _round2(min(600.0, max(0.0, _to_float(attendance.get("practical_score")))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _round2(min(600.0, max(0.0, sum(_to_float(value) for value in scores.values()))))
    if isinstance(scores, list):
        return _round2(min(600.0, max(0.0, sum(_to_float(value) for value in scores))))
    measurement_score = _measurement_practical_score(attendance)
    return 600.0 if measurement_score is None else measurement_score


def _measurement_practical_score(attendance: Dict[str, Any]) -> float | None:
    gender = str(attendance.get("gender", "") or "").strip().lower()
    jump = _to_float_or_none(attendance.get("long_jump_cm"))
    shuttle = _to_float_or_none(attendance.get("shuttle_run_sec"))
    if gender not in {"male", "m", "남", "남자", "female", "f", "여", "여자"} or jump is None or shuttle is None:
        return None
    male = gender in {"male", "m", "남", "남자"}
    jump_point = _long_jump_point(jump, male)
    shuttle_point = _shuttle_point(shuttle, male)
    return _round2((jump_point + shuttle_point) * 3)


def _long_jump_point(value: float, male: bool) -> int:
    thresholds = [276, 271, 266, 261, 256, 251, 246, 241, 236, 231] if male else [233, 228, 223, 218, 213, 208, 203, 198, 193, 188]
    points = [100, 97, 94, 91, 88, 85, 82, 79, 76, 73]
    for minimum, point in zip(thresholds, points):
        if value >= minimum:
            return point
    return 70


def _shuttle_point(value: float, male: bool) -> int:
    thresholds = [8.50, 8.70, 8.90, 9.10, 9.30, 9.50, 9.70, 9.90, 10.10, 10.30] if male else [9.80, 10.00, 10.20, 10.40, 10.60, 10.80, 11.00, 11.20, 11.40, 11.60]
    points = [100, 97, 94, 91, 88, 85, 82, 79, 76, 73]
    for maximum, point in zip(thresholds, points):
        if value <= maximum:
            return point
    return 70


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if raw in (None, ""):
        return 0.0
    values = raw if isinstance(raw, list) else [raw]
    measures = [int(float(value)) for value in values if value not in (None, "")]
    return float(max([VIOLENCE_DEDUCTIONS.get(measure, 0) for measure in measures], default=0))


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    text = f"{getattr(item, 'category', '') or ''} {getattr(item, 'subject', '') or ''}"
    if "한국사" in text:
        return "한국사"
    if "역사" in text or "도덕" in text or "윤리" in text:
        return "사회"
    return normalize_category(str(getattr(item, "category", "") or ""))


def _include_semester(item: Any, include_grade3_semester2: bool = False) -> bool:
    limit = (3, 2) if include_grade3_semester2 else (3, 1)
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= limit


def _weighted_average(rows: List[Dict[str, Any]], field: str) -> float:
    credit_sum = sum(max(0.0, float(row["credit"])) for row in rows)
    if credit_sum <= 0:
        return sum(float(row[field]) for row in rows) / len(rows)
    return sum(float(row[field]) * max(0.0, float(row["credit"])) for row in rows) / credit_sum


def _to_int(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _to_float_or_none(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _to_float(value: Any, default: float = 0.0) -> float:
    parsed = _to_float_or_none(value)
    return default if parsed is None else parsed


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"입학처 공식 페이지: {OFFICIAL_URL}",
        "p.49: 스포츠과학과 실기전형 모집인원 30명, 학생부교과 40%(400점) + 실기고사 60%(600점), 총점 1000점, 수능최저 없음",
        "p.51: 스포츠과학과 체육실기는 제자리멀리뛰기 100점×3, 10M 왕복달리기 100점×3",
        "p.64: 2027년 2월 졸업 예정자는 3학년 1학기까지, 2026년 2월 이전 졸업자는 3학년 2학기까지 반영",
        "p.65: 실기/실적위주 실기전형 예·체능은 국어/수학/영어/사회(한국사 포함)/과학 중 석차등급 우수 최대 10과목 반영",
        "p.65: 진로선택은 국어/영어/수학/사회(한국사 포함)/과학 중 상위 3과목, A 분포 40% 미만=1등급, 40% 이상=2등급, B=3등급, C=5등급",
        "p.66: 400점 만점 환산표 1=400, 2=384, 3=368, 4=352, 5=328, 6=304, 7=280, 8=256, 9=232; 소수 셋째자리 반올림",
        "p.66: 출결점수표는 실기/실적위주 체육특기자전형용으로 스포츠과학과 실기전형에는 별도 출결 배점 없음",
        "p.69: 실기/실적위주 학교폭력 조치사항은 전형총점 1000점 기준 1~3호 50점, 4~5호 100점, 6~7호 150점, 8~9호 200점 감점",
    ]
