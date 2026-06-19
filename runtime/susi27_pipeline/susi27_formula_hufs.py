#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한국외국어대학교 2027 수시 글로벌스포츠산업학부 학교장추천전형 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_DOWN
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "한국외국어대학교"
FORMULA_KEY = "HUFS_2027_RECOMMENDATION_RECORD1000"
PDF_PATH = "source_files/pdfs_official/한국외국어대학교/2027_한국외국어대학교_수시모집요강.pdf"
PDF_SHA256 = "22a0bc5971ce98441cd2536d3992d4b5791275bdca83518596dae4bccab74a61"
OFFICIAL_URL = "https://adms.hufs.ac.kr/index.do"
ALLOWED_GROUPS = {"국어", "수학", "영어", "사회", "과학", "한국사"}
GRADE_POINTS = {1: 1000, 2: 960, 3: 890, 4: 770, 5: 600, 6: 400, 7: 230, 8: 110, 9: 0}
ACHIEVEMENT_POINTS = {"A": 1000, "B": 960, "C": 890}
POINT_TO_GRADE = {1000: 1, 960: 2, 890: 3, 770: 4, 600: 5, 400: 6, 230: 7, 110: 8, 0: 9}


def calc_hufs_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    violence = _school_violence_measures(attendance)
    if violence:
        return result_cls(
            "school_violence_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            1000.0,
            0.0,
            None,
            None,
            [{"category": "학교폭력", "subject": "조치사항 기재", "measures": violence}],
            FORMULA_KEY,
            _evidence(),
            ["학교장추천전형은 학교폭력 조치사항이 기재되어 있는 자 지원 불가"],
        )

    selected, warnings = _select_subjects(transcript, normalize_category)
    missing = sorted(ALLOWED_GROUPS - {item["category"] for item in selected})
    semesters = {(item["grade"], item["semester"]) for item in selected}
    if not selected or missing or len(semesters) < 5:
        if missing:
            warnings.append("학교장추천전형 필수 반영교과 성적 없음: " + ", ".join(missing))
        if len(semesters) < 5:
            warnings.append("5개 학기 이상의 학교생활기록부 성적 요건 미충족")
        return result_cls(
            "missing_record_subjects",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            1000.0,
            0.0,
            None,
            None,
            selected,
            FORMULA_KEY,
            _evidence(),
            warnings,
        )

    record_score = _truncate6(_weighted_average(selected, "point"))
    avg_grade = _truncate6(_weighted_average(selected, "converted_grade"))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        1000.0,
        0.0,
        record_score,
        avg_grade,
        selected,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _select_subjects(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], List[str]]:
    selected: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        if group not in ALLOWED_GROUPS:
            continue
        row = _subject_point(item, group)
        if row is None:
            warnings.append(f"{getattr(item, 'subject', '')} 환산 가능 성적지표 없음")
            continue
        selected.append(row)
    return selected, warnings


def _subject_point(item: Any, group: str) -> Dict[str, Any] | None:
    achievement = str(getattr(item, "achievement", "") or "").strip().upper()
    rank_grade = _to_int(getattr(item, "rank_grade", None))
    raw_score = _to_float_or_none(getattr(item, "raw_score", None))

    if achievement in ACHIEVEMENT_POINTS and rank_grade is None:
        point = ACHIEVEMENT_POINTS[achievement]
        converted_grade = {"A": 1, "B": 2, "C": 3}[achievement]
        source = "achievement"
    else:
        grade_point = GRADE_POINTS.get(rank_grade) if rank_grade is not None else None
        raw_point = _raw_score_point(group, raw_score)
        candidates = [value for value in [grade_point, raw_point] if value is not None]
        if not candidates:
            return None
        point = max(candidates)
        converted_grade = POINT_TO_GRADE[point]
        source = "raw_score" if raw_point == point and grade_point != point else "rank_grade"

    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 0), 0.0),
        "point": point,
        "converted_grade": converted_grade,
        "source": source,
    }


def _raw_score_point(group: str, raw_score: float | None) -> int | None:
    if raw_score is None:
        return None
    if group == "수학":
        thresholds = [(90, 1000), (80, 960), (70, 890), (60, 770), (50, 600), (40, 400), (30, 230), (20, 110)]
    else:
        thresholds = [(90, 1000), (85, 960), (80, 890), (75, 770), (70, 600), (60, 400), (50, 230), (40, 110)]
    for minimum, point in thresholds:
        if raw_score >= minimum:
            return point
    return 0


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    text = f"{getattr(item, 'category', '') or ''} {getattr(item, 'subject', '') or ''}"
    if "한국사" in text:
        return "한국사"
    if "역사" in text or "도덕" in text or "윤리" in text:
        return "사회"
    return normalize_category(str(getattr(item, "category", "") or ""))


def _include_semester(item: Any) -> bool:
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= (3, 1)


def _school_violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if raw in (None, ""):
        return []
    values = raw if isinstance(raw, list) else [raw]
    return [int(float(value)) for value in values if value not in (None, "")]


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


def _truncate6(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_DOWN))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"입학처 공식 페이지: {OFFICIAL_URL}",
        "p.20: 글로벌스포츠산업학부 학교장추천 모집인원 4명, 학교폭력 조치사항 기재자는 지원 불가",
        "p.21: 학교장추천전형 수능최저는 국어/수학/영어/탐구 중 2개 영역 등급 합 6 이내",
        "p.21: 학교생활기록부 교과 1000점(100%), 별도 고사 없음",
        "p.38: 반영교과는 국어, 수학, 영어, 사회(역사/도덕 포함), 과학, 한국사 전 과목, 3학년 1학기까지 동일 비율",
        "p.38: 공통/일반선택은 등급환산점수 또는 원점수환산점수 중 상윗값, 진로선택은 성취도 환산점수",
        "p.38: 환산점수 1=1000, 2=960, 3=890, 4=770, 5=600, 6=400, 7=230, 8=110, 9=0; 진로 A=1000/B=960/C=890",
    ]
