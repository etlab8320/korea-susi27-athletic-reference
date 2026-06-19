#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""국립목포대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Optional, Tuple


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _semester_lte(item: Any, attendance: Dict[str, Any]) -> bool:
    include_grade3_semester2 = bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))
    limit = (3, 2) if include_grade3_semester2 else (3, 1)
    return (int(item.grade), int(item.semester)) <= limit


def _attendance_score(attendance: Dict[str, Any]) -> float:
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0)
    if absent >= 21:
        return 90.4
    return _round2(90.4 + (1 - absent / 21) * 9.6)


def _career_additive(transcript: List[Any], attendance: Dict[str, Any]) -> Tuple[float, List[Dict[str, Any]]]:
    table = {"A": 5.0, "B": 4.0, "C": 3.0}
    candidates: List[Dict[str, Any]] = []
    for item in transcript:
        if not _semester_lte(item, attendance):
            continue
        achievement = str(item.achievement or "").strip().upper()
        if item.rank_grade is None and achievement in table:
            candidates.append({
                "grade": item.grade,
                "semester": item.semester,
                "category": item.category,
                "subject": item.subject,
                "achievement": achievement,
                "point": table[achievement],
            })
    candidates.sort(key=lambda x: x["point"], reverse=True)
    selected = candidates[:3]
    while len(selected) < 3:
        selected.append({"category": "진로선택보정", "subject": "미이수 0점", "point": 0.0})
    return _round2(sum(x["point"] for x in selected) / 3), selected


def _group_average(subjects: List[Any], normalize_category: Callable[[str], str], group: str, attendance: Dict[str, Any]) -> Optional[float]:
    selected = []
    for item in subjects:
        if item.rank_grade is None or not _semester_lte(item, attendance):
            continue
        if normalize_category(item.category) == group:
            selected.append(item)
    credits = sum(float(x.credit or 0) for x in selected)
    if credits <= 0:
        return None
    return sum(int(x.rank_grade) * float(x.credit or 0) for x in selected) / credits


def _selected_average(transcript: List[Any], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> Tuple[Optional[float], List[Dict[str, Any]], List[str]]:
    warnings: List[str] = []
    groups = ["국어", "영어", "수학"]
    selected: List[Dict[str, Any]] = []
    weighted_sum = 0.0
    credit_sum = 0.0

    social_avg = _group_average(transcript, normalize_category, "사회", attendance)
    science_avg = _group_average(transcript, normalize_category, "과학", attendance)
    if social_avg is None and science_avg is None:
        warnings.append("사회/과학 교과군 성적 없음")
        optional_group = None
    elif science_avg is None or (social_avg is not None and social_avg <= science_avg):
        optional_group = "사회"
    else:
        optional_group = "과학"
    if optional_group:
        groups.append(optional_group)

    for item in transcript:
        if item.rank_grade is None or not _semester_lte(item, attendance):
            continue
        group = normalize_category(item.category)
        if group not in groups:
            continue
        credit = float(item.credit or 0)
        if credit <= 0:
            continue
        weighted_sum += int(item.rank_grade) * credit
        credit_sum += credit
        selected.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": credit,
            "rank_grade": int(item.rank_grade),
        })
    if credit_sum <= 0:
        return None, selected, warnings + ["반영 가능 교과 성적 없음"]
    return _round2(weighted_sum / credit_sum), selected, warnings


def calc_mokpo_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    track = row.get("admission_track", "")
    if row.get("university_id") == "187" or row.get("quota") == "0" or row.get("정원") == "0" or "종합" in str(track):
        return result_cls("non_calculation_track", "목포대학교", row.get("department", ""), track, None, None, None, None, None, [], "MOKPO_2027_NO_RECRUIT_OR_HOLISTIC", ["목포대 체육학과 학생부종합 지역인재는 모집인원표상 미모집/정성평가 row"], ["계산 대상 아님"])

    avg, selected, warnings = _selected_average(transcript, normalize_category, attendance)
    if avg is None:
        return result_cls("missing_plugin", "목포대학교", row.get("department", ""), track, None, None, 0.0, None, None, selected, "MOKPO_2027_COURSE900_ATT100_CAREER_ADD5", ["목포대 2027 수시모집요강 p.8~9"], warnings)
    course = _round2(809 + ((9 - avg) / 8) * 91)
    att = _attendance_score(attendance)
    career, career_subjects = _career_additive(transcript, attendance)
    total = _round2(course + att + career)
    evidence = [
        "목포대학교 2027 수시모집요강 p.4 모집인원: 체육학과 교과일반 8, 학생부교과 지역인재 5, 학생부종합 지역인재 미모집",
        "p.8~9: 학생부교과위주 교과성적 900점 + 출석 100점 = 1,000점",
        "p.8: 필수 국어/영어/수학 + 선택 사회(도덕) 또는 과학 중 우수 교과군 전과목, 진로선택 미반영",
        "p.9: 교과성적 = 809 + ((9.00 - 등급평균) / 8) * 91",
        "p.9: 출석성적 = 90.4 + (1 - 결석일수/21) * 9.6, 21일 이상 90.4",
        "p.10: 진로선택 상위 3개 A=5/B=4/C=3 평균을 최종점수에 가산",
    ]
    return result_cls("ready", "목포대학교", row.get("department", ""), track, total, 1005.0, 0.0, total, avg, selected + career_subjects + [{"category": "출석", "subject": "출석성적", "point": att}], "MOKPO_2027_COURSE900_ATT100_CAREER_ADD5", evidence, warnings)
