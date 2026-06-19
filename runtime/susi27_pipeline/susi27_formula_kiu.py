#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""경일대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Callable, Dict, List, Tuple


PDF_PATH = "source_files/pdfs_official/경일대학교/2027_경일대학교_수시모집요강.pdf"
FORMULA_KEY = "KIU_2027_OFFICIAL_RECORD_ATTENDANCE_COMPONENTS"
NON_CALC_KEY = "KIU_2027_NON_CALCULATION_STUDENT_RECORD_COMPREHENSIVE"
GROUPS = {"국어", "수학", "영어", "사회", "과학"}
ACHIEVEMENT_GRADE = {"A": 1, "B": 2, "C": 3}
GRADE_POINTS = {
    360.0: {1: 360.0, 2: 342.0, 3: 324.0, 4: 306.0, 5: 288.0, 6: 270.0, 7: 252.0, 8: 234.0, 9: 216.0},
    252.0: {1: 252.0, 2: 239.4, 3: 226.8, 4: 214.2, 5: 201.6, 6: 189.0, 7: 176.4, 8: 163.8, 9: 151.2},
    108.0: {1: 108.0, 2: 102.6, 3: 97.2, 4: 91.8, 5: 86.4, 6: 81.0, 7: 75.6, 8: 70.2, 9: 64.8},
    72.0: {1: 72.0, 2: 68.4, 3: 64.8, 4: 61.2, 5: 57.6, 6: 54.0, 7: 50.4, 8: 46.8, 9: 43.2},
}
ATTENDANCE_BANDS = [
    (1, 1.00),
    (3, 0.95),
    (5, 0.90),
    (8, 0.85),
    (11, 0.80),
    (14, 0.75),
    (17, 0.70),
    (20, 0.65),
    (999, 0.60),
]


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value or "{}")
    return {}


def _round(value: float, places: str) -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _category(item: Any, normalize_category: Callable[[str], str]) -> str:
    return normalize_category(str(getattr(item, "category", "") or ""))


def _regular_candidates(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    candidates = []
    for item in transcript:
        if getattr(item, "rank_grade", None) is None:
            continue
        grade = int(item.rank_grade)
        group = _category(item, normalize_category)
        if grade not in range(1, 10) or group not in GROUPS:
            continue
        candidates.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(getattr(item, "credit", 1) or 1),
            "converted_grade": grade,
            "point": 10 - grade,
            "source": "common_general_rank_grade",
        })
    return sorted(candidates, key=lambda x: (x["converted_grade"], -x["credit"], x["subject"]))


def _with_three_group_minimum(candidates: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    warnings = []
    selected = candidates[:9]
    selected_groups = {item["category"] for item in selected}
    if len(selected_groups) >= 3 or len({item["category"] for item in candidates}) < 3:
        if len(selected_groups) < 3:
            warnings.append("국/영/수/사/과 3개 교과 필수 조건을 충족하는 입력 과목 부족")
        return selected, warnings

    by_group: Dict[str, List[Dict[str, Any]]] = {}
    for item in candidates:
        by_group.setdefault(item["category"], []).append(item)
    for group in sorted(set(by_group) - selected_groups):
        replacement = by_group[group][0]
        if replacement in selected:
            continue
        removable = sorted(
            [item for item in selected if sum(1 for x in selected if x["category"] == item["category"]) > 1],
            key=lambda x: (-x["converted_grade"], x["credit"], x["subject"]),
        )
        if not removable:
            continue
        selected.remove(removable[0])
        selected.append(replacement)
        if len({item["category"] for item in selected}) >= 3:
            break
    return sorted(selected, key=lambda x: (x["converted_grade"], -x["credit"], x["subject"])), warnings


def _career_subjects(transcript: List[Any]) -> List[Dict[str, Any]]:
    selected = []
    for item in transcript:
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if achievement not in ACHIEVEMENT_GRADE:
            continue
        grade = ACHIEVEMENT_GRADE[achievement]
        selected.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": "진로선택",
            "subject": item.subject,
            "credit": float(getattr(item, "credit", 1) or 1),
            "converted_grade": grade,
            "point": 10 - grade,
            "source": "career_achievement",
        })
    selected = sorted(selected, key=lambda x: (x["converted_grade"], -x["credit"], x["subject"]))[:3]
    while len(selected) < 3:
        selected.append({
            "category": "진로선택",
            "subject": f"진로선택 부족과목 {len(selected) + 1}",
            "credit": 0.0,
            "converted_grade": 3,
            "point": 7,
            "source": "missing_career_subject_c_grade",
        })
    return selected


def _track_config(row: Dict[str, Any]) -> Tuple[float, float, str, str]:
    track = row.get("admission_track", "")
    if track == "면접":
        return 252.0, 28.0, "interview_score", "KIU_2027_RECORD252_ATTENDANCE28_INTERVIEW120"
    if track == "실기":
        return 108.0, 12.0, "practical_score", "KIU_2027_RECORD108_ATTENDANCE12_PRACTICAL280"
    if track == "경기실적":
        return 72.0, 8.0, "competition_score", "KIU_2027_RECORD72_ATTENDANCE8_COMPETITION320"
    return 360.0, 40.0, "", "KIU_2027_RECORD360_ATTENDANCE40"


def _attendance_score(attendance: Dict[str, Any], full_score: float) -> float:
    days = int(float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0))
    for max_days, ratio in ATTENDANCE_BANDS:
        if days <= max_days:
            return _round(full_score * ratio, "0.1")
    return _round(full_score * 0.60, "0.1")


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    if "school_violence_deduction" in attendance:
        return float(attendance.get("school_violence_deduction") or 0)
    measure = int(float(attendance.get("school_violence_measure", 0) or 0))
    if measure >= 8:
        return 20.0
    if measure >= 6:
        return 10.0
    if measure >= 4:
        return 5.0
    return 0.0


def _blocked(row: Dict[str, Any], result_cls: Any, selected: List[Dict[str, Any]], warnings: List[str]) -> Any:
    return result_cls(
        "kiu_transcript_detail_unavailable",
        "경일대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        selected,
        "KIU_2027_NEEDS_9_REGULAR_SUBJECTS",
        [f"경일대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}", "p.71: 공통/일반선택 상위 9과목 + 진로선택 상위 3과목 반영"],
        warnings + [f"지원 산식 입력을 갖춘 공통/일반선택 과목 {len(selected)}개: 9개 미만이면 추정 계산 금지"],
    )


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    return result_cls(
        "non_calculation_track",
        "경일대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        [],
        NON_CALC_KEY,
        [f"경일대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}", "p.71: 학생부종합전형은 학생부(교과+비교과)를 활용한 종합평가(정성평가)"],
        ["학생부종합은 정량 내신 환산 산식으로 계산하지 않음"],
    )


def calc_kiu_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    if row.get("admission_track") == "학생부종합":
        return _non_calculation(row, result_cls)

    record_full, attendance_full, other_field, formula_key = _track_config(row)
    regular, warnings = _with_three_group_minimum(_regular_candidates(transcript, normalize_category))
    if len(regular) < 9:
        return _blocked(row, result_cls, regular, warnings)

    career = _career_subjects(transcript)
    selected = regular[:9] + career
    avg_grade = _round(sum(float(item["converted_grade"]) for item in selected) / 12.0, "0.01")
    band_grade = min(9, max(1, int(avg_grade)))
    course_score = GRADE_POINTS[record_full][band_grade]
    attendance_score = _attendance_score(attendance, attendance_full)
    record_score = _round(course_score + attendance_score, "0.1")
    other_full = 400.0 - record_full - attendance_full
    other_score = float(attendance.get(other_field, other_full) or 0) if other_field else 0.0
    deduction = _school_violence_deduction(attendance)
    total = _round(record_score + other_score - deduction, "0.01")

    selected.append({"category": "교과", "subject": f"전학년 환산등급 {avg_grade}", "point": course_score, "converted_grade": band_grade})
    selected.append({"category": "출결", "subject": "전학년 미인정 결석일수 반영", "point": attendance_score})
    if deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})

    evidence = [
        f"경일대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.71: 교과90%(360점)+출석10%(40점), 공통/일반선택 9과목 + 진로선택 3과목 총 12과목",
        "p.71: 국/영/수/사/과 상위 9과목, 3개 교과에서 교과별 1과목 필수 반영",
        "p.71: 진로선택 상위 3과목, A=1등급/B=2등급/C=3등급, 진로선택 없을 시 C=3등급",
        "p.71: 전학년 환산등급은 소수 셋째 자리 반올림, 환산등급 구간별 반영점수표 적용",
        "p.72: 출석성적은 전학년 결석일수 합산, 질병 결석 제외, 40/28/24/12/8점별 등급표 적용",
    ]
    return result_cls(
        "ready",
        "경일대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        record_full + attendance_full,
        other_full,
        total,
        avg_grade,
        selected,
        formula_key if formula_key else FORMULA_KEY,
        evidence,
        warnings,
    )
