#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한서대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_DOWN
import json
from typing import Any, Callable, Dict, List, Tuple


GRADE_POINTS = {1: 10.0, 2: 9.0, 3: 8.0, 4: 7.0, 5: 6.0, 6: 5.0, 7: 4.0, 8: 3.0, 9: 2.0}
CAREER_POINTS = {"A": 9.5, "B": 6.5, "C": 3.0}
COURSE_90_TABLE: List[Tuple[float, float, float]] = [
    (9.400, 10.000, 90.000), (8.900, 9.399, 87.300), (8.600, 8.899, 85.275),
    (8.300, 8.599, 83.250), (8.000, 8.299, 81.225), (7.700, 7.999, 79.200),
    (7.400, 7.699, 77.175), (7.100, 7.399, 75.150), (6.800, 7.099, 73.125),
    (6.500, 6.799, 71.100), (6.150, 6.499, 69.075), (5.700, 6.199, 67.050),
    (5.350, 5.699, 65.025), (5.050, 5.349, 63.000), (4.750, 5.049, 60.975),
    (4.450, 4.749, 58.950), (4.150, 4.449, 56.925), (3.850, 4.149, 54.900),
    (3.550, 3.849, 52.875), (3.250, 3.549, 50.850), (2.950, 3.249, 48.825),
    (2.650, 2.949, 46.800), (2.000, 2.649, 45.000),
]
ATTENDANCE_10 = [(0, 0, 10.0), (1, 4, 9.8), (5, 8, 9.4), (9, 11, 9.0), (12, 15, 8.0), (16, 19, 6.0), (20, 999, 5.0)]
SECURITY_FORMULA_KEY = "HANSEO_2027_SECURITY_RECORD_BY_PRACTICAL500_INTERVIEW300"
SECURITY_RECORD_TABLE = [
    (600.0, 600.0, 95.0),
    (545.0, 600.0, 90.0),
    (490.0, 545.0, 85.0),
    (435.0, 490.0, 80.0),
    (380.0, 435.0, 75.0),
    (325.0, 380.0, 70.0),
    (270.0, 325.0, 65.0),
    (215.0, 270.0, 60.0),
    (180.0, 215.0, 55.0),
    (0.0, 180.0, 50.0),
]


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value or "{}")
    return {}


def _trunc3(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_DOWN))


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    norm = normalize_category(raw)
    if norm == "국어":
        return "국어"
    if norm == "영어" or "외국어" in raw:
        return "외국어"
    if norm == "수학":
        return "수학"
    if norm in {"사회", "과학", "한국사"}:
        return "사회과학"
    return "기타"


def _candidate(item: Any, group: str, point: float, source: str) -> Dict[str, Any]:
    return {
        "grade": item.grade,
        "semester": item.semester,
        "category": group,
        "subject": item.subject,
        "credit": float(item.credit or 1),
        "point": point,
        "source": source,
    }


def _within_semester_limit(item: Any, include_grade3_semester2: bool) -> bool:
    limit = (3, 2) if include_grade3_semester2 else (3, 1)
    grade = int(float(getattr(item, "grade", 0) or 0))
    semester = int(float(getattr(item, "semester", 0) or 0))
    return (grade, semester) <= limit


def _select_subjects(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
    include_grade3_semester2: bool = False,
) -> List[Dict[str, Any]]:
    buckets = {"국어": [], "외국어": [], "수학": [], "사회과학": [], "진로": []}
    for item in transcript:
        if not _within_semester_limit(item, include_grade3_semester2):
            continue
        group = _group(item, normalize_category)
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if getattr(item, "rank_grade", None) is not None and group in buckets and group != "진로":
            grade = int(item.rank_grade)
            buckets[group].append(_candidate(item, group, GRADE_POINTS[grade], "rank_grade"))
        elif achievement in CAREER_POINTS:
            buckets["진로"].append(_candidate(item, "진로", CAREER_POINTS[achievement], f"career_{achievement}"))

    selected: List[Dict[str, Any]] = []
    for group in ["국어", "외국어", "수학", "사회과학", "진로"]:
        values = sorted(buckets[group], key=lambda x: (-float(x["point"]), -float(x["credit"]), x["subject"]))[:2]
        selected.extend(values)
        for idx in range(2 - len(values)):
            selected.append({"category": group, "subject": f"{group} 부족 {idx + 1}", "credit": 1.0, "point": 2.0, "source": "missing_subject_grade9"})
    return selected


def _course_score(selected: List[Dict[str, Any]]) -> Tuple[float, float]:
    x = _trunc3(sum(float(item["point"]) for item in selected) / 10.0)
    for low, high, score in COURSE_90_TABLE:
        if low <= x <= high:
            return score, x
    return 45.0, x


def _attendance_days(attendance: Dict[str, Any]) -> int:
    return int(float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0))


def _attendance_score(attendance: Dict[str, Any]) -> float:
    days = _attendance_days(attendance)
    for start, end, score in ATTENDANCE_10:
        if start <= days <= end:
            return score
    return 5.0


def _input_float(attendance: Dict[str, Any], key: str, default: float) -> float:
    try:
        value = attendance.get(key, default)
        if value in (None, ""):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _practical_score(attendance: Dict[str, Any], full_score: float) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return max(0.0, min(full_score, _input_float(attendance, "practical_score", full_score)))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return max(0.0, min(full_score, sum(_input_float(scores, key, 0.0) for key in scores)))
    if isinstance(scores, list):
        total = 0.0
        for score in scores:
            try:
                total += float(score)
            except (TypeError, ValueError):
                continue
        return max(0.0, min(full_score, total))
    return full_score


def _security_record_score(practical_score: float) -> Tuple[float, float, float]:
    scaled = max(0.0, min(600.0, practical_score * 600.0 / 500.0))
    for low, high, record_100 in SECURITY_RECORD_TABLE:
        if (low == high and scaled == high) or (low <= scaled < high):
            return record_100 * 2.0, record_100, scaled
    return 100.0, 50.0, scaled


def _security_result(row: Dict[str, Any], attendance: Dict[str, Any], result_cls: Any) -> Any:
    practical = _practical_score(attendance, 500.0)
    interview = max(0.0, min(300.0, _input_float(attendance, "interview_score", 300.0)))
    record, record_100, scaled = _security_record_score(practical)
    total = record + practical + interview
    selected = [
        {"category": "실기", "subject": "경호비서학과 실기고사", "point": practical},
        {"category": "학생부", "subject": f"실기점수 600점 기준 환산 {scaled:.3f}", "point": record},
        {"category": "면접", "subject": "면접고사", "point": interview},
        {"category": "학생부 100점 기준", "subject": "표4 환산점수", "point": record_100},
    ]
    evidence = [
        "한서대학교 2027 수시모집요강 p.24: 경호비서학과 학생부20%+실기50%+면접30%, 총점 1,000점",
        "p.28 표4: 일반전형 경호비서학과는 실기점수 기준으로 학교생활기록부 점수 산출",
        "p.28 표4: 실기점수 600만점 기준 600=학생부100점 기준 95, 545~600미만=90 ... 180미만=50",
        "p.34: 경호비서학과 실기 10m 왕복달리기 200점 + 윗몸일으키기 300점 = 500점",
    ]
    return result_cls(
        "ready",
        "한서대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        record,
        200.0,
        practical,
        total,
        None,
        selected,
        SECURITY_FORMULA_KEY,
        evidence,
        [],
    )


def calc_hanseo_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    if row.get("department") == "경호비서학과":
        return _security_result(row, attendance, result_cls)
    include_grade3_semester2 = bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))
    selected = _select_subjects(transcript, normalize_category, include_grade3_semester2)
    course, x_score = _course_score(selected)
    att = _attendance_score(attendance)
    record = course + att
    practical = float((_json_field(row, "practical_events_json")).get("practical_full_score") or 0)
    total = record + practical
    evidence = [
        "한서대학교 2027 수시모집요강 p.24: 레저해양스포츠학과 학생부10%+실기90%, 총점 1,000점",
        "p.25: 2027년 2월 졸업예정자는 3학년 1학기까지, 2027년 2월 이전 졸업자는 3학년 2학기까지 반영",
        "p.25~27: 지정교과 10과목 평균석차등급점수 X, 표1 성취도 A=9.5/B=6.5/C=3, 표2 일반전형 교과90점 환산표",
        "p.25: 출결 미인정 결석만 반영, 0일=10점/1~4일=9.8/5~8일=9.4/9~11일=9/12~15일=8/16~19일=6/20일 이상=5",
    ]
    selected.append({"category": "평균석차등급점수", "subject": "X", "point": x_score})
    selected.append({"category": "출결", "subject": f"미인정 결석 {_attendance_days(attendance)}일", "point": att})
    return result_cls("ready", "한서대학교", row.get("department", ""), row.get("admission_track", ""), record, 100.0, practical, total, None, selected, "HANSEO_2027_LEISURE_RECORD100_PRACTICAL900", evidence, [])
