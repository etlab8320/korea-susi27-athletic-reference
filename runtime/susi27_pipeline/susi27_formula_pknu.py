#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""부경대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import Any, Callable, Dict, Iterable, List, Tuple


UNIVERSITY = "부경대학교"
PDF_PATH = "source_files/pdfs_official/부경대학교/2027_부경대학교_수시모집요강.pdf"
FORMULA_KEY = "PKNU_2027_OFFICIAL_RECORD_ATTENDANCE_PRACTICAL"
NON_CALC_KEY = "PKNU_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"
COURSE_POINTS = {1: 900.0, 2: 895.0, 3: 890.0, 4: 880.0, 5: 870.0, 6: 860.0, 7: 840.0, 8: 815.0, 9: 790.0}
CAREER_POINTS = {"A": 2.0, "B": 1.5, "C": 1.0}
ALLOWED_GROUPS = {"국어", "영어", "수학", "한국사", "사회", "과학"}


def _round(value: float, places: str = "0.01") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _truncate(value: float, places: str = "0.0001") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_DOWN))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    return int(_to_float(value, float(default)))


def _before_3_1(item: Any) -> bool:
    return (_to_int(getattr(item, "grade", 0)), _to_int(getattr(item, "semester", 0))) <= (3, 1)


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    normalized = normalize_category(raw)
    if normalized in ALLOWED_GROUPS:
        return normalized
    if "역사" in raw or "도덕" in raw:
        return "사회"
    return "기타"


def _regular_rows(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    rows = []
    for item in transcript:
        if not _before_3_1(item) or getattr(item, "rank_grade", None) in (None, ""):
            continue
        group = _group(item, normalize_category)
        grade = _to_int(getattr(item, "rank_grade", None), -1)
        credit = _to_float(getattr(item, "credit", 1), 1.0)
        if group not in ALLOWED_GROUPS or grade not in COURSE_POINTS or credit <= 0:
            continue
        rows.append({
            "grade": _to_int(getattr(item, "grade", 0)),
            "semester": _to_int(getattr(item, "semester", 0)),
            "category": group,
            "subject": str(getattr(item, "subject", "") or ""),
            "credit": credit,
            "converted_grade": grade,
            "source": "rank_grade",
        })
    return rows


def _career_score(transcript: List[Any], normalize_category: Callable[[str], str]) -> Tuple[float, List[Dict[str, Any]]]:
    total = 0.0
    selected = []
    for item in transcript:
        if not _before_3_1(item) or _group(item, normalize_category) not in ALLOWED_GROUPS:
            continue
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if achievement not in CAREER_POINTS:
            continue
        credit = _to_float(getattr(item, "credit", 1), 1.0)
        point = (credit / 5.0) * CAREER_POINTS[achievement]
        total += point
        selected.append({
            "grade": _to_int(getattr(item, "grade", 0)),
            "semester": _to_int(getattr(item, "semester", 0)),
            "category": _group(item, normalize_category),
            "subject": str(getattr(item, "subject", "") or ""),
            "credit": credit,
            "achievement": achievement,
            "career_point": point,
            "source": "career_achievement",
        })
    return total, selected


def _career_grade_deduction(score: float) -> float:
    if score >= 5.0:
        return 0.2
    if score >= 4.0:
        return 0.1
    return 0.0


def _course_point_from_grade(grade: float) -> float:
    bounded = max(1.0, min(9.0, grade))
    lower = int(bounded)
    if abs(bounded - lower) < 0.000001 or lower == 9:
        return COURSE_POINTS[lower]
    upper = lower + 1
    return COURSE_POINTS[lower] - ((bounded - lower) * (COURSE_POINTS[lower] - COURSE_POINTS[upper]))


def _course_score(transcript: List[Any], normalize_category: Callable[[str], str]) -> Tuple[float, float, List[Dict[str, Any]]]:
    regular = _regular_rows(transcript, normalize_category)
    credit_sum = sum(row["credit"] for row in regular)
    if credit_sum <= 0:
        return 0.0, 9.0, []
    base_grade = _truncate(sum(row["converted_grade"] * row["credit"] for row in regular) / credit_sum)
    career_score, career = _career_score(transcript, normalize_category)
    final_grade = _truncate(max(1.0, base_grade - _career_grade_deduction(career_score)))
    course = _truncate(_course_point_from_grade(final_grade), "0.001")
    if credit_sum < 60.0:
        course = max(0.0, course - 5.0)
    selected = list(regular) + career
    selected.append({"category": "교과", "subject": f"기준등급 {base_grade:g}, 진로점수 {career_score:g}, 최종등급 {final_grade:g}", "point": course})
    return _round(course, "0.001"), final_grade, selected


def _attendance_days(attendance: Dict[str, Any]) -> int:
    days = _to_int(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)))
    late = _to_int(attendance.get("unexcused_late_early_leave_result", 0))
    late += _to_int(attendance.get("unexcused_late", 0))
    late += _to_int(attendance.get("unexcused_early_leave", 0))
    late += _to_int(attendance.get("unexcused_result", 0))
    return days + late // 3


def _attendance_score(attendance: Dict[str, Any]) -> Tuple[float, int]:
    days = _attendance_days(attendance)
    if days <= 2:
        return 100.0, days
    if days <= 6:
        return 94.0, days
    if days <= 12:
        return 88.0, days
    if days <= 20:
        return 82.0, days
    return 76.0, days


def _practical_score(attendance: Dict[str, Any], full_score: float) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        return min(full_score, max(0.0, sum(_to_float(score) for score in scores)))
    if attendance.get("practical_raw_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_raw_score"))))
    return full_score


def _violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get("school_violence_measures", attendance.get("school_violence_measure", attendance.get("학교폭력조치", "")))
    if isinstance(raw, list):
        return [_to_int(value) for value in raw if _to_int(value) > 0]
    if isinstance(raw, str) and "," in raw:
        return [_to_int(value) for value in raw.split(",") if _to_int(value) > 0]
    measure = _to_int(raw)
    return [measure] if measure > 0 else []


def _violence_deduction(attendance: Dict[str, Any]) -> float:
    table = {1: 10.0, 2: 50.0, 3: 50.0, 4: 80.0, 5: 80.0, 6: 100.0, 7: 100.0, 8: 100.0, 9: 100.0}
    return sum(table.get(measure, 0.0) for measure in _violence_measures(attendance))


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    evidence = [
        f"부경대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.24-p.25: 학생부종합 사회적배려대상자Ⅰ/Ⅱ/Ⅲ은 서류종합평가 1,000점",
        "p.42: 학생부종합은 학교생활기록부를 바탕으로 학업역량, 진로역량, 공동체역량을 종합 정성평가",
    ]
    return result_cls("non_calculation_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], NON_CALC_KEY, evidence, [])


def _is_practical_track(row: Dict[str, Any]) -> bool:
    return row.get("admission_track") == "실기우수인재"


def calc_pknu_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    if row.get("q_status") == "non_calculation_track" or "사회배려대상자" in str(row.get("admission_track", "")):
        return _non_calculation(row, result_cls)

    course, reflected_grade, selected = _course_score(transcript, normalize_category)
    attendance_score, days = _attendance_score(attendance)
    stage1_total = _round(course + attendance_score, "0.001")
    practical_full = 600.0 if _is_practical_track(row) else 0.0
    if _is_practical_track(row):
        record_full = 400.0
        record_score = _round(stage1_total * 0.4)
        other_score = _practical_score(attendance, practical_full)
    else:
        record_full = 1000.0
        record_score = stage1_total
        other_score = 0.0
    deduction = _violence_deduction(attendance)
    total = _round(max(0.0, record_score + other_score - deduction))
    selected_summary = list(selected)
    selected_summary.append({"category": "출석", "subject": f"미인정 결석 환산 {days}일", "point": attendance_score})
    if _is_practical_track(row):
        selected_summary.append({"category": "1단계", "subject": "학생부 교과성적+출석성적 x 0.4", "point": record_score})
        selected_summary.append({"category": "실기", "subject": "기초실기 200점 + 전공실기 400점", "point": other_score})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "조치사항 누적 총점 감점", "point": -deduction})
    evidence = [
        f"부경대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.12/p.28: 교과성적우수인재·농어촌인재·미래인재는 학생부 교과성적 900점 + 출석성적 100점",
        "p.21: 실기우수인재 해양스포츠학과 1단계 학생부 교과성적900+출석100, 2단계 1단계성적400+실기600",
        "p.21: 해양스포츠학과 실기 기초실기 100m 달리기 200점, 전공실기 에르고미터 1,000m 400점",
        "p.36-p.39: 예·체능계 반영교과, 교과성적등급 산출 및 900점 등급별 점수표",
        "p.40: 출석성적 0~2일 100, 3~6일 94, 7~12일 88, 13~20일 82, 21일 이상 76",
        "p.40: 학교폭력 1호 10점, 2~3호 50점, 4~5호 80점, 6~9호 100점 감점",
    ]
    return result_cls("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record_score, record_full, practical_full, total, reflected_grade, selected_summary, FORMULA_KEY, evidence, [])
