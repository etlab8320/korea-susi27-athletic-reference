#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""백석대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "백석대학교"
PDF_PATH = "source_files/pdfs_official/백석대학교/2027_백석대학교_수시모집요강.pdf"
FORMULA_KEY = "BAEKSEOK_2027_OFFICIAL_RECORD_PRACTICAL"
NON_CALC_KEY = "BAEKSEOK_2027_CREATIVE_TALENT_NON_CALCULATION"
PRACTICAL_RAW_FULL = 75.0
TRACK_ALIASES = {"일반": "일반실기", "지역인재": "지역인재", "농어촌": "농어촌학생"}
REFLECTED_GROUPS = {"국어", "수학", "영어", "사회", "한국사", "과학"}
CAREER_TABLE = [
    (1.00, 1.49, 90.0), (1.50, 1.99, 85.0), (2.00, 2.49, 80.0),
    (2.50, 2.99, 75.0), (3.00, 3.49, 70.0), (3.50, 3.99, 65.0),
    (4.00, 4.49, 60.0), (4.50, 4.99, 55.0), (5.00, 5.49, 50.0),
    (5.50, 5.99, 45.0), (6.00, 9.00, 40.0),
]


def _round(value: float, places: str = "0.01") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _trunc2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_DOWN))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _before_3_1(item: Any) -> bool:
    return (int(getattr(item, "grade", 0)), int(getattr(item, "semester", 0))) <= (3, 1)


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    normalized = normalize_category(raw)
    if normalized in REFLECTED_GROUPS:
        return normalized
    if "외국어" in raw or "영어" in raw:
        return "영어"
    if "역사" in raw or "도덕" in raw:
        return "사회"
    return "기타"


def _record_percent(row: Dict[str, Any]) -> float:
    return 60.0 if row.get("department") == "특수체육교육과" else 40.0


def _practical_full(row: Dict[str, Any]) -> float:
    return 400.0 if row.get("department") == "특수체육교육과" else 600.0


def _regular_candidates(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for item in transcript:
        if not _before_3_1(item) or getattr(item, "rank_grade", None) is None:
            continue
        rank = int(item.rank_grade)
        if rank < 1 or rank > 9:
            continue
        group = _group(item, normalize_category)
        if group not in REFLECTED_GROUPS:
            continue
        rows.append({
            "grade": int(getattr(item, "grade", 0)),
            "semester": int(getattr(item, "semester", 0)),
            "category": group,
            "subject": str(getattr(item, "subject", "") or ""),
            "credit": _to_float(getattr(item, "credit", 1), 1.0),
            "converted_grade": rank,
            "source": "rank_grade",
        })
    return sorted(rows, key=lambda row: (row["converted_grade"], -row["credit"], row["subject"]))[:15]


def _missing_regular(index: int) -> Dict[str, Any]:
    return {
        "grade": None,
        "semester": None,
        "category": "부족과목",
        "subject": f"부족 반영과목 {index}",
        "credit": 10.0,
        "converted_grade": 9,
        "source": "official_missing_subject_credit10_grade9",
    }


def _regular_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    selected = _regular_candidates(transcript, normalize_category)
    while len(selected) < 15:
        selected.append(_missing_regular(len(selected) + 1))
    return selected[:15]


def _ratio_value(item: Any, *names: str) -> float:
    for name in names:
        value = getattr(item, name, None)
        if value not in (None, ""):
            return _to_float(value)
    return 0.0


def _ratio_or_none(item: Any, *names: str) -> float | None:
    for name in names:
        value = getattr(item, name, None)
        if value not in (None, ""):
            return _to_float(value)
    return None


def _career_grade(item: Any) -> float | None:
    achievement = str(getattr(item, "achievement", "") or "").strip().upper()
    if achievement == "A":
        ratio = _ratio_or_none(item, "achievement_a_ratio", "a_ratio", "student_ratio")
        return None if ratio is None else 1.0 + ratio / 100.0 * 2.0
    if achievement == "B":
        ratio = _ratio_or_none(item, "achievement_ab_ratio", "ab_ratio", "student_ratio")
        return None if ratio is None else 2.0 + ratio / 100.0 * 2.0
    if achievement == "C":
        ratio = _ratio_or_none(item, "achievement_abc_ratio", "abc_ratio", "student_ratio")
        return None if ratio is None else 4.0 + ratio / 100.0 * 2.0
    return None


def _career_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for item in transcript:
        if not _before_3_1(item):
            continue
        group = _group(item, normalize_category)
        converted = _career_grade(item)
        if converted is None:
            continue
        rows.append({
            "grade": int(getattr(item, "grade", 0)),
            "semester": int(getattr(item, "semester", 0)),
            "category": group,
            "subject": str(getattr(item, "subject", "") or ""),
            "credit": _to_float(getattr(item, "credit", 1), 1.0),
            "converted_grade": _round(converted, "0.01"),
            "achievement": str(getattr(item, "achievement", "") or "").strip().upper(),
            "source": "career_achievement_ratio",
        })
    rows.sort(key=lambda row: (row["converted_grade"], -row["credit"], row["subject"]))
    selected = rows[:3]
    while len(selected) < 3:
        selected.append({
            "grade": None,
            "semester": None,
            "category": "진로부족",
            "subject": f"부족 진로과목 {len(selected) + 1}",
            "credit": 0.0,
            "converted_grade": 6.0,
            "source": "official_missing_career_subject_grade6",
        })
    return selected


def _regular_score(subjects: List[Dict[str, Any]]) -> Tuple[float, float]:
    credit_sum = sum(float(item["credit"]) for item in subjects)
    avg = sum(float(item["credit"]) * float(item["converted_grade"]) for item in subjects) / credit_sum
    return _round((10.0 - avg) * 30.0 + 540.0), _round(avg, "0.0001")


def _career_score(subjects: List[Dict[str, Any]]) -> Tuple[float, float]:
    avg = _trunc2(sum(float(item["converted_grade"]) for item in subjects) / len(subjects))
    for low, high, score in CAREER_TABLE:
        if low <= avg <= high:
            return score, avg
    return 40.0, avg


def _attendance_days(attendance: Dict[str, Any]) -> int:
    return int(_to_float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0))))


def _attendance_100(days: int) -> float:
    if days == 0:
        return 100.0
    if days <= 3:
        return 85.0
    if days <= 8:
        return 70.0
    if days <= 15:
        return 55.0
    return 40.0


def _practical_score(row: Dict[str, Any], attendance: Dict[str, Any]) -> float:
    full = _practical_full(row)
    if attendance.get("practical_score") not in (None, ""):
        return _to_float(attendance.get("practical_score"))
    if attendance.get("practical_raw_score") not in (None, ""):
        return _round(_to_float(attendance.get("practical_raw_score")) / PRACTICAL_RAW_FULL * full)
    return full


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    values = attendance.get("school_violence_measures")
    if values in (None, ""):
        values = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(values, list):
        values = [values]
    total = 0.0
    for value in values:
        measure = int(_to_float(value))
        if measure > 0:
            total += 10.0 if measure >= 9 else float(measure)
    return total


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    evidence = [
        f"백석대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "목차 및 전형 세부사항: 창의인재는 학생부종합 서류평가/면접 정성평가 전형",
    ]
    return result_cls("non_calculation_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], NON_CALC_KEY, evidence, ["학생부종합 전형은 정량 교과점수 자동 산출 대상이 아님"])


def calc_baekseok_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    track = str(row.get("admission_track", "") or "")
    if track == "창의인재":
        return _non_calculation(row, result_cls)
    if track not in TRACK_ALIASES:
        return result_cls("baekseok_unknown_track", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [], ["지원하지 않는 전형명"])

    regular = _regular_subjects(transcript, normalize_category)
    career = _career_subjects(transcript, normalize_category)
    regular_100, avg_regular = _regular_score(regular)
    career_100, avg_career = _career_score(career)
    percent = _record_percent(row) / 100.0
    course_score = _round((regular_100 + career_100) * percent)
    days = _attendance_days(attendance)
    attendance_score = _round(_attendance_100(days) * percent)
    record_score = _round(course_score + attendance_score)
    practical_full = _practical_full(row)
    practical_score = _practical_score(row, attendance)
    deduction = _school_violence_deduction(attendance)
    total = _round(record_score + practical_score - deduction)

    selected = regular + career
    selected.append({"category": "교과", "subject": "상위 15개 과목 810점 환산", "point": _round(regular_100 * percent), "average_grade": avg_regular})
    selected.append({"category": "진로", "subject": "상위 3개 진로과목 90점 환산", "point": _round(career_100 * percent), "average_grade": avg_career})
    selected.append({"category": "출결", "subject": f"미인정 결석 {days}일", "point": attendance_score})
    if deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})

    evidence = [
        f"백석대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.4/p.35: 특수체육교육과 학생부60+실기40, 스포츠과학부 학생부40+실기60, 수능최저 없음",
        "p.7-p.8: 석차등급 상위 15개 과목 810점 + 전 교과 성취도/학생비율 있는 상위 3개 진로과목 90점 = 교과 900점",
        "p.8: 성취도만 있고 학생비율이 없는 진로과목은 미반영",
        "p.8: 출결 0일 100, 1~3일 85, 4~8일 70, 9~15일 55, 16일 이상 40",
        "p.35-p.37: 실기 기초체력 3종목, 각 25점, 총 75점 원점수를 실기 환산점수로 반영",
        "p.10: 학교폭력 조치사항 1~8호 각 호수만큼 감점, 9호 10점 감점",
    ]
    return result_cls("ready", UNIVERSITY, row.get("department", ""), track, record_score, _record_percent(row) * 10.0, practical_full, total, avg_regular, selected, FORMULA_KEY, evidence, [])
