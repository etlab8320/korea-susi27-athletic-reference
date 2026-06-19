#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""중부대학교 2027 수시 체육계열 정량 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "중부대학교"
PRACTICAL_KEY = "JUNGBU_2027_PRACTICAL_RECORD20_PRACTICAL80"
RECORD100_KEY = "JUNGBU_2027_RECORD100"
PDF_PATH = "source_files/pdfs_official/중부대학교/2027_중부대학교_수시모집요강.pdf"
PDF_SHA256 = "5e17fa43b088d4715510da510fa9c3a244949b7b83654b409f52ac04e427bc74"
ALLOWED_GROUPS = {"국어", "영어", "수학", "사회", "과학", "한국사"}
PRACTICAL_TRACK = "실기우수자"
RECORD100_TRACKS = {"학생부우수자", "농어촌"}
CAREER_GRADES = {"A": 2.0, "B": 4.0, "C": 6.0}
VIOLENCE_DEDUCTIONS = {1: 30.0, 2: 30.0, 3: 30.0, 4: 70.0, 5: 70.0, 6: 70.0, 7: 100.0, 8: 200.0, 9: 200.0}


PRACTICAL_POINTS = [
    (1.00, 1.99, 200.0),
    (2.00, 2.49, 195.0),
    (2.50, 2.99, 190.0),
    (3.00, 3.49, 185.0),
    (3.50, 3.99, 180.0),
    (4.00, 4.49, 175.0),
    (4.50, 4.99, 170.0),
    (5.00, 5.49, 165.0),
    (5.50, 5.99, 160.0),
    (6.00, 6.49, 155.0),
    (6.50, 6.99, 150.0),
    (7.00, 7.49, 145.0),
    (7.50, 7.99, 140.0),
    (8.00, 8.49, 135.0),
    (8.50, 8.99, 130.0),
    (9.00, 9.00, 120.0),
]

RECORD100_POINTS = [
    (1.00, 1.99, 1000.0),
    (2.00, 2.19, 980.0),
    (2.20, 2.39, 960.0),
    (2.40, 2.59, 940.0),
    (2.60, 2.79, 920.0),
    (2.80, 2.99, 900.0),
    (3.00, 3.19, 880.0),
    (3.20, 3.39, 860.0),
    (3.40, 3.59, 840.0),
    (3.60, 3.79, 820.0),
    (3.80, 3.99, 800.0),
    (4.00, 4.19, 780.0),
    (4.20, 4.39, 760.0),
    (4.40, 4.59, 740.0),
    (4.60, 4.79, 720.0),
    (4.80, 4.99, 700.0),
    (5.00, 5.19, 680.0),
    (5.20, 5.39, 660.0),
    (5.40, 5.59, 640.0),
    (5.60, 5.79, 620.0),
    (5.80, 5.99, 600.0),
    (6.00, 6.19, 580.0),
    (6.20, 6.39, 560.0),
    (6.40, 6.59, 540.0),
    (6.60, 6.79, 520.0),
    (6.80, 6.99, 500.0),
    (7.00, 7.99, 480.0),
    (8.00, 8.99, 460.0),
    (9.00, 9.00, 440.0),
]


def calc_jungbu_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    track = row.get("admission_track", "")
    if track == PRACTICAL_TRACK:
        return _result(row, transcript, attendance, result_cls, normalize_category, 200.0, 800.0, PRACTICAL_POINTS, PRACTICAL_KEY)
    if track in RECORD100_TRACKS:
        return _result(row, transcript, attendance, result_cls, normalize_category, 1000.0, 0.0, RECORD100_POINTS, RECORD100_KEY)
    return result_cls("missing_plugin", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], RECORD100_KEY, _evidence(), ["중부대 공식 정량 산식 대상 외 전형"])


def _result(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
    record_full: float,
    practical_full: float,
    points: List[Tuple[float, float, float]],
    formula_key: str,
) -> Any:
    selected = _select_top10(transcript, normalize_category)
    avg_grade = _round2(sum(item["converted_grade"] for item in selected) / len(selected))
    record_score = _point_for_average(avg_grade, points)
    practical_score = _practical_score(attendance, practical_full)
    violence = _school_violence_deduction(attendance)
    reflected = selected + _practical_reflection(practical_full, practical_score)
    if violence:
        reflected.append({"category": "학교폭력", "subject": "전형총점 감점", "point": -violence})
    total = _round2(max(0.0, record_score + practical_score - violence))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        record_full,
        practical_score,
        total,
        avg_grade,
        reflected,
        formula_key,
        _evidence(),
        [],
    )


def _select_top10(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        if group not in ALLOWED_GROUPS:
            continue
        converted = _converted_grade(item)
        if converted is not None:
            rows.append(_subject_row(item, group, converted))
    rows.sort(key=lambda row: (row["converted_grade"], -row["credit"], row["grade"], row["semester"], row["subject"]))
    selected = rows[:10]
    while len(selected) < 10:
        selected.append({"grade": 0, "semester": 0, "category": "부족과목", "subject": "최저등급 대체", "credit": 1.0, "converted_grade": 9.0})
    return selected


def _converted_grade(item: Any) -> float | None:
    rank_grade = _to_float_or_none(getattr(item, "rank_grade", None))
    if rank_grade is not None and 1.0 <= rank_grade <= 9.0:
        return _round2(rank_grade)
    achievement = str(getattr(item, "achievement", "") or "").strip().upper()
    return CAREER_GRADES.get(achievement)


def _subject_row(item: Any, group: str, converted_grade: float) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 0), 0.0),
        "converted_grade": converted_grade,
    }


def _point_for_average(avg_grade: float, table: List[Tuple[float, float, float]]) -> float:
    for low, high, point in table:
        if low <= avg_grade <= high:
            return point
    return table[-1][2]


def _practical_score(attendance: Dict[str, Any], full_score: float) -> float:
    if full_score <= 0:
        return 0.0
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return _round2(min(full_score, max(0.0, _to_float(attendance.get("practical_score")))))
    return full_score


def _practical_reflection(practical_full: float, practical_score: float) -> List[Dict[str, Any]]:
    if practical_full <= 0:
        return []
    return [{"category": "실기", "subject": "실기고사", "point": practical_score}]


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if raw in (None, ""):
        return 0.0
    values = raw if isinstance(raw, list) else [raw]
    measures = [int(float(value)) for value in values if value not in (None, "")]
    return max([VIOLENCE_DEDUCTIONS.get(measure, 0.0) for measure in measures], default=0.0)


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    text = f"{getattr(item, 'category', '') or ''} {getattr(item, 'subject', '') or ''}"
    if "한국사" in text:
        return "한국사"
    if "역사" in text or "도덕" in text or "윤리" in text:
        return "사회"
    return normalize_category(str(getattr(item, "category", "") or ""))


def _include_semester(item: Any) -> bool:
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= (3, 1)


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
        "lines 5469-5480: 학생부우수자 스포츠재활복지학전공 3명, 스포츠건강관리학전공 3명",
        "lines 6339-6341: 농어촌 특수체육교육과 1명 이내",
        "lines 7467-7481: 실기우수자 스포츠재활복지학전공 8명, 스포츠건강관리학전공 9명, 특수체육교육과 18명",
        "lines 7533-7577: 실기우수자 학생부(교과) 20%(200점) + 실기고사 80%(800점)",
        "lines 7804-7959: 특수체육교육과 실기 3종목 및 등급 간 배점 간격 17.1점",
        "lines 8700-8756: 국어/외국어(영어)/수학/사회(한국사 포함)/과학 교과 중 상위 10과목 반영",
        "lines 8808-8854: 학교폭력 조치사항은 전형총점에서 호수별 감점",
        "lines 9099-9224: 학생부 100% 전형 1,000점 만점 환산표",
        "lines 9226-9293: 실기우수자전형 학생부 20% 200점 만점 환산표",
    ]
