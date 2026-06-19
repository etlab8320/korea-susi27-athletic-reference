#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""우송대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "우송대학교"
PDF_PATH = "source_files/pdfs_official/우송대학교/2027_우송대학교_수시모집요강.pdf"
FORMULA_KEY = "WOOSONG_2027_OFFICIAL_RECORD_ATTENDANCE_BONUS"
NON_CALC_KEY = "WOOSONG_2027_STUDENT_RECORD_COMPREHENSIVE_NON_CALCULATION"
TWELVE_TRACKS = {"교과중심", "지역인재", "자기추천", "농어촌학생", "기초생활및차상위"}


def _round(value: float, places: str = "0.01") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _raw_category(item: Any) -> str:
    return str(getattr(item, "category", "") or "")


def _bucket(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = _raw_category(item)
    normalized = normalize_category(raw)
    subject = str(getattr(item, "subject", "") or "")
    joined = f"{raw} {subject}"
    if normalized == "국어" or "한문" in joined:
        return "korean"
    if normalized in {"수학", "영어"} or "제2외국어" in joined or "외국어" in joined:
        return "math_english"
    if normalized in {"사회", "과학", "한국사"}:
        return "social_science"
    return "other"


def _allowed_for_bonus(item: Any, normalize_category: Callable[[str], str]) -> bool:
    return normalize_category(_raw_category(item)) in {"국어", "수학", "영어"}


def _subject_row(item: Any, normalize_category: Callable[[str], str]) -> Dict[str, Any] | None:
    if (int(getattr(item, "grade", 0)), int(getattr(item, "semester", 0))) > (3, 1):
        return None
    if getattr(item, "rank_grade", None) is None:
        return None
    converted = int(item.rank_grade)
    if converted < 1 or converted > 9:
        return None
    bucket = _bucket(item, normalize_category)
    if bucket == "other":
        return None
    return {
        "grade": int(getattr(item, "grade", 0)),
        "semester": int(getattr(item, "semester", 0)),
        "category": _raw_category(item),
        "bucket": bucket,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 1), 1.0),
        "converted_grade": converted,
        "source": "rank_grade",
    }


def _filler(bucket: str, index: int) -> Dict[str, Any]:
    return {
        "grade": None,
        "semester": None,
        "category": bucket,
        "bucket": bucket,
        "subject": f"부족 반영과목 {index}",
        "credit": 0.0,
        "converted_grade": 9,
        "source": "official_missing_subject_filled_as_grade_9",
    }


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str], required_each: int, total: int) -> List[Dict[str, Any]]:
    rows = [row for item in transcript if (row := _subject_row(item, normalize_category))]
    rows.sort(key=lambda row: (row["converted_grade"], -row["credit"], row["subject"]))
    selected: List[Dict[str, Any]] = []
    used: set[int] = set()
    for bucket in ("korean", "math_english", "social_science"):
        candidates = [(idx, row) for idx, row in enumerate(rows) if row["bucket"] == bucket]
        for idx, row in candidates[:required_each]:
            selected.append(row)
            used.add(idx)
        while sum(1 for row in selected if row["bucket"] == bucket) < required_each:
            selected.append(_filler(bucket, len(selected) + 1))
    remaining = [row for idx, row in enumerate(rows) if idx not in used]
    selected.extend(remaining[: max(0, total - len(selected))])
    while len(selected) < total:
        selected.append(_filler("free", len(selected) + 1))
    return selected[:total]


def _career_bonus(transcript: List[Any], normalize_category: Callable[[str], str]) -> float:
    explicit_values = []
    points = {"A": 3.0, "B": 1.5, "C": 0.5}
    for item in transcript:
        if (int(getattr(item, "grade", 0)), int(getattr(item, "semester", 0))) > (3, 1):
            continue
        if _bucket(item, normalize_category) == "other":
            continue
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if achievement in points:
            explicit_values.append(points[achievement])
    explicit_values.sort(reverse=True)
    return _round(4.0 + sum(explicit_values[:2]))


def _unit_bonus(track: str, transcript: List[Any], attendance: Dict[str, Any], normalize_category: Callable[[str], str]) -> float:
    explicit = attendance.get("woosong_unit_bonus", attendance.get("unit_bonus"))
    if explicit not in (None, ""):
        return _to_float(explicit)
    if track not in TWELVE_TRACKS:
        return 0.0
    credits = 0.0
    for item in transcript:
        if (int(getattr(item, "grade", 0)), int(getattr(item, "semester", 0))) > (3, 1):
            continue
        if _allowed_for_bonus(item, normalize_category):
            credits += _to_float(getattr(item, "credit", 1), 1.0)
    return 50.0 if credits >= 50 else 0.0


def _attendance_score(attendance: Dict[str, Any], full_score: float) -> Tuple[float, int]:
    days = int(_to_float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0))))
    return max(full_score - max(days - 3, 0) * 3.0, 0.0), days


def _school_violence(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(_to_float(value)) for value in raw if value not in (None, "")]
    measure = max(measures) if measures else 0
    if 4 <= measure <= 7:
        return 10.0
    if measure >= 8:
        return 20.0
    return 0.0


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    return result_cls(
        "non_calculation_track",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        [],
        NON_CALC_KEY,
        [f"우송대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}", "p.17-p.19: 학생부종합은 학생부 종합평가/면접 정성평가"],
        ["학생부종합 전형은 정량 교과점수 자동 산출 대상이 아님"],
    )


def calc_woosong_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    track = str(row.get("admission_track", "") or "")
    if track in {"면접형", "서류형"}:
        return _non_calculation(row, result_cls)
    if track == "교과면접":
        selected = _select_subjects(transcript, normalize_category, 1, 6)
        course_full, attendance_full, other_full = 720.0, 80.0, 200.0
        formula_subtract = 10.0
    elif track in TWELVE_TRACKS:
        selected = _select_subjects(transcript, normalize_category, 2, 12)
        course_full, attendance_full, other_full = 900.0, 100.0, 0.0
        formula_subtract = 60.0
    else:
        return result_cls("woosong_unknown_track", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [], ["지원하지 않는 전형명"])

    avg_grade = sum(row["converted_grade"] for row in selected) / len(selected)
    career_bonus = _career_bonus(transcript, normalize_category)
    unit_bonus = _unit_bonus(track, transcript, attendance, normalize_category)
    course_score = _round(course_full - (avg_grade - 1.0) * 20.0 - formula_subtract + career_bonus + unit_bonus)
    attendance_score, days = _attendance_score(attendance, attendance_full)
    other_score = _to_float(attendance.get("interview_score"), other_full) if other_full else 0.0
    deduction = _school_violence(attendance)
    record_score = _round(course_score + attendance_score)
    total = _round(record_score + other_score - deduction)

    selected.append({"category": "교과", "subject": f"평균등급 {avg_grade:.4f}", "point": course_score})
    selected.append({"category": "진로", "subject": "상위 2과목 가산점", "point": career_bonus})
    if unit_bonus:
        selected.append({"category": "환산", "subject": "국영수 50단위 이상", "point": unit_bonus})
    selected.append({"category": "출결", "subject": f"미인정 결석 {days}일", "point": attendance_score})
    if deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})

    evidence = [
        f"우송대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.7: 스포츠건강재활학과 모집인원 교과중심15/지역인재3/자기추천4/교과면접38/농어촌5/기초생활3",
        "p.8-p.16: 학생부교과 각 전형 수능최저 미적용 및 전형요소",
        "p.25-p.26: 교과중심/지역인재/자기추천/농어촌/기초생활 교과900+출석100, 교과면접 교과720+출석80",
        "p.25-p.26: 12과목/6과목 반영교과, 부족과목 9등급 처리, 진로선택 및 이수단위 가산점",
        "p.29: 교과성적 산출식",
        "p.31: 출석성적은 미인정 결석만 반영, 질병/지각/조퇴 제외",
    ]
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        track,
        record_score,
        course_full + attendance_full,
        other_full,
        total,
        _round(avg_grade),
        selected,
        FORMULA_KEY,
        evidence,
        [],
    )
