#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""광주대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Optional, Tuple


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _semester_lte(item: Any) -> bool:
    return (int(item.grade), int(item.semester)) <= (3, 1)


def _table_score(avg: float, practical: bool) -> float:
    general = [
        (1.00, 1.00, 900), (1.01, 1.50, 800), (1.51, 2.00, 750),
        (2.01, 2.50, 700), (2.51, 3.00, 650), (3.01, 3.50, 600),
        (3.51, 4.00, 550), (4.01, 4.50, 500), (4.51, 5.00, 450),
        (5.01, 5.50, 400), (5.51, 6.00, 350), (6.01, 6.50, 300),
        (6.51, 7.00, 250), (7.01, 7.50, 200), (7.51, 8.00, 150),
        (8.01, 8.50, 100), (8.51, 9.00, 0),
    ]
    practical_col = [270, 240, 225, 210, 195, 180, 165, 150, 135, 120, 105, 90, 75, 60, 45, 30, 0]
    if avg <= 1.0:
        return float(270 if practical else 900)
    for idx, (start, end, score) in enumerate(general[1:], start=1):
        if start <= avg <= end:
            return float(practical_col[idx] if practical else score)
    return 0.0


def _attendance_score(absent: int, practical: bool) -> float:
    table = [(0, 0, 30, 100), (1, 2, 24, 80), (3, 5, 15, 50)]
    for start, end, practical_score, general_score in table:
        if start <= absent <= end:
            return float(practical_score if practical else general_score)
    return 0.0


def _no_attendance_record(attendance: Dict[str, Any]) -> bool:
    if attendance.get("no_attendance_record") or attendance.get("출결성적없음"):
        return True
    if attendance.get("qualification_exam") or attendance.get("검정고시"):
        return True
    if attendance.get("foreign_high_school") or attendance.get("외국고"):
        return True
    if attendance.get("has_attendance_record") is False:
        return True
    return False


def _foreign_high_school(attendance: Dict[str, Any]) -> bool:
    return bool(attendance.get("foreign_high_school") or attendance.get("외국고"))


def _school_violence_deduction(attendance: Dict[str, Any], practical: bool) -> Tuple[float, List[int]]:
    values = attendance.get("school_violence_measures")
    if values in (None, ""):
        values = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(values, list):
        values = [values]
    measures = [int(float(value)) for value in values if value not in (None, "")]
    total = 0.0
    for measure in measures:
        if measure >= 8:
            total += 60.0 if practical else 200.0
        elif measure >= 6:
            total += 45.0 if practical else 150.0
        elif measure >= 4:
            total += 30.0 if practical else 100.0
        elif measure >= 1:
            total += 15.0 if practical else 50.0
    return total, measures


def _group_key(group: str) -> Optional[str]:
    if group in {"국어", "영어", "수학"}:
        return group
    if group in {"사회", "과학", "한국사"}:
        return "사회/과학/한국사"
    return None


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> Tuple[List[Dict[str, Any]], float]:
    buckets: Dict[str, List[Dict[str, Any]]] = {k: [] for k in ["국어", "영어", "수학", "사회/과학/한국사"]}
    for item in transcript:
        if not _semester_lte(item) or item.rank_grade is None:
            continue
        key = _group_key(normalize_category(item.category))
        if not key:
            continue
        buckets[key].append({
            "grade": item.grade,
            "semester": item.semester,
            "category": key,
            "subject": item.subject,
            "credit": item.credit,
            "rank_grade": int(item.rank_grade),
        })

    selected: List[Dict[str, Any]] = []
    for key, values in buckets.items():
        values.sort(key=lambda x: x["rank_grade"])
        chosen = values[:4]
        while len(chosen) < 4:
            chosen.append({
                "category": key,
                "subject": "부족 과목 9등급 처리",
                "credit": 0,
                "rank_grade": 9,
                "source": "광주대 공식요강: 교과별 4과목 미만 시 부족 과목 9등급 처리",
            })
        selected.extend(chosen)
    avg = _round2(sum(x["rank_grade"] for x in selected) / len(selected))
    return selected, avg


def calc_gwangju_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    track = row.get("admission_track", "")
    practical = "실기" in track
    formula_key = "GWANGJU_2027_PRACTICAL_COURSE270_ATT30_PRACTICAL700" if practical else "GWANGJU_2027_GENERAL_COURSE900_ATT100"
    selected, avg = _select_subjects(transcript, normalize_category)
    course = _table_score(avg, practical)
    foreign_high_school = _foreign_high_school(attendance)
    if foreign_high_school:
        course *= 0.5
    no_attendance = _no_attendance_record(attendance)
    absent = int(float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0))
    att = 24.0 if practical and no_attendance else 80.0 if no_attendance else _attendance_score(absent, practical)
    practical_full = 700.0 if practical else 0.0
    record = course + att
    record_full = 300.0 if practical else 1000.0
    violence_deduction, violence_measures = _school_violence_deduction(attendance, practical)
    total = record + practical_full - violence_deduction
    evidence = [
        "광주대학교 2027 수시모집요강 p.7 모집인원: 스포츠과학부 일반학생 39명, 실기일반 14명",
        "p.23: 실기일반 스포츠과학부 학생부성적 30%(교과27+출결3)+실기70",
        "p.29~30: 국어/영어/수학/사회+과학+한국사 각 4과목, 진로선택 미반영, 부족 과목 9등급 처리, 산출등급별 취득점수",
        "p.30: 외국고교 출신자는 교과 취득점수의 50%만 인정",
        "p.30: 학교폭력 조치사항 감점 1~3호/4~5호/6~7호/8~9호 구간별 적용",
        "p.30: 출결 0일/1~2일/3~5일/6일 이상 점수표",
    ]
    attendance_subject = "출결성적 없는 자" if no_attendance else f"무단 결석 {absent}일"
    selected_subjects = list(selected)
    if foreign_high_school:
        selected_subjects.append({"category": "외국고교", "subject": "교과 취득점수 50% 인정", "point": course})
    selected_subjects.append({"category": "출결", "subject": attendance_subject, "point": att})
    if violence_deduction:
        selected_subjects.append({
            "category": "학교폭력",
            "subject": f"조치사항 {','.join(map(str, violence_measures))}호",
            "point": -violence_deduction,
        })
    return result_cls(
        "ready",
        "광주대학교",
        row.get("department", ""),
        track,
        record,
        record_full,
        practical_full,
        total,
        avg,
        selected_subjects,
        formula_key,
        evidence,
        [],
    )
