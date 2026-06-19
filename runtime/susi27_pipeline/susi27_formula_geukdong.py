#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""극동대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Callable, Dict, List


FORMULA_KEY = "GEUKDONG_2027_SPORTS_REHAB_GENERAL_RECORD400_PRACTICAL600"
PDF_PATH = "source_files/pdfs_official/극동대학교/2027_극동대학교_수시모집요강.pdf"
RANK_POINTS = {1: 9.0, 2: 8.0, 3: 7.0, 4: 6.0, 5: 5.0, 6: 4.0, 7: 3.0, 8: 2.0, 9: 1.0}
CORE_GROUPS = {"국어", "영어", "수학", "사회", "과학", "한국사"}
CONVERSION_BANDS = [
    (90.0, 360.0),
    (85.0, 352.0),
    (80.0, 344.0),
    (75.0, 336.0),
    (70.0, 328.0),
    (65.0, 320.0),
    (60.0, 312.0),
    (55.0, 304.0),
    (50.0, 296.0),
    (45.0, 288.0),
    (40.0, 280.0),
    (35.0, 272.0),
    (30.0, 264.0),
    (25.0, 256.0),
    (20.0, 248.0),
    (15.0, 240.0),
    (10.0, 232.0),
    (0.0, 224.0),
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


def _within_semester_limit(item: Any, attendance: Dict[str, Any]) -> bool:
    include_grade3_semester2 = bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))
    limit = (3, 2) if include_grade3_semester2 else (3, 1)
    return (int(item.grade), int(item.semester)) <= limit


def _is_reflected_group(item: Any, normalize_category: Callable[[str], str]) -> bool:
    raw_category = str(getattr(item, "category", "") or "")
    group = normalize_category(raw_category)
    if group in CORE_GROUPS:
        return True
    return "전문교과1" in raw_category.replace(" ", "")


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw_category = str(getattr(item, "category", "") or "")
    if "전문교과1" in raw_category.replace(" ", ""):
        return "전문교과1"
    return normalize_category(raw_category)


def _rank_candidates(transcript: List[Any], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    candidates = []
    for item in transcript:
        if not _within_semester_limit(item, attendance) or getattr(item, "rank_grade", None) is None:
            continue
        rank_grade = int(item.rank_grade)
        if rank_grade not in RANK_POINTS or not _is_reflected_group(item, normalize_category):
            continue
        point = RANK_POINTS[rank_grade]
        candidates.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": _group(item, normalize_category),
            "subject": item.subject,
            "credit": float(getattr(item, "credit", 1) or 1),
            "converted_grade": rank_grade,
            "point": point,
            "source": "rank_grade",
        })
    return sorted(candidates, key=lambda x: (-float(x["point"]), -float(x["credit"]), x["subject"]))[:8]


def _missing_candidate(index: int) -> Dict[str, Any]:
    return {
        "category": "부족과목",
        "subject": f"부족과목 {index}",
        "credit": 0.0,
        "converted_grade": None,
        "point": 0.0,
        "source": "missing_subject_zero",
    }


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    selected = _rank_candidates(transcript, normalize_category, attendance)
    while len(selected) < 8:
        selected.append(_missing_candidate(len(selected) + 1))
    return selected


def _converted_academic_score(normalized_sum_score: float) -> float:
    for threshold, converted in CONVERSION_BANDS:
        if normalized_sum_score >= threshold:
            return converted
    return 224.0


def _attendance_days(attendance: Dict[str, Any]) -> int:
    return int(float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", attendance.get("무단결석", 0))) or 0))


def _attendance_score(days: int) -> float:
    if days <= 2:
        return 40.0
    if days <= 6:
        return 32.0
    if days <= 15:
        return 24.0
    if days <= 30:
        return 16.0
    return 8.0


def _practical_full(row: Dict[str, Any]) -> float:
    practical = _json_field(row, "practical_events_json")
    return float(practical.get("practical_full_score") or 600)


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    if "school_violence_deduction" in attendance:
        return float(attendance.get("school_violence_deduction") or 0)
    if attendance.get("school_violence_measures"):
        return 10.0
    return 0.0


def calc_geukdong_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    selected = _select_subjects(transcript, normalize_category, attendance)
    raw_sum = sum(float(item["point"]) for item in selected)
    normalized_sum = _round(raw_sum / 8.0 * 10.0, "0.000001")
    academic = _converted_academic_score(normalized_sum)
    days = _attendance_days(attendance)
    attendance_point = _attendance_score(days)
    record = academic + attendance_point
    practical_full = _practical_full(row)
    practical_score = float(attendance.get("practical_score", practical_full) or 0)
    deduction = _school_violence_deduction(attendance)
    total = _round(record + practical_score - deduction, "0.01")

    selected.append({
        "category": "환산",
        "subject": "교과 합산점수 360점 환산",
        "point": academic,
        "raw_sum_score": raw_sum,
        "normalized_sum_score": normalized_sum,
    })
    selected.append({"category": "출결", "subject": f"미인정 결석 {days}일", "point": attendance_point})
    if deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})

    graded = [item for item in selected[:8] if item.get("converted_grade") is not None]
    avg_grade = None
    if graded:
        avg_grade = _round(sum(float(item["converted_grade"]) for item in graded) / len(graded), "0.000001")

    evidence = [
        f"극동대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.30: 스포츠재활학과(일반학생) 학생부 최고 400점은 교과성적 360점 + 출결상황 40점",
        "p.30: 반영교과는 국어/영어/수학/사회/과학/한국사/전문교과1 중 석차등급 산출 과목 상위 8과목",
        "p.30: 과목 석차등급 반영점수 1~9등급 = 9/8/7/6/5/4/3/2/1, 부족 과목은 0점 처리",
        "p.31: 스포츠재활학과(일반학생) 출결 40점 표 0~2일 40, 3~6일 32, 7~15일 24, 16~30일 16, 31일 이상 8",
        "p.31: 실기위주 일반학생(스포츠재활학과) 교과 360점 기준 합산점수 환산표 360~224",
        "p.38: 실기위주 일반학생 스포츠재활학과 학생부 400점(40%) + 실기 600점(60%)",
    ]
    warnings = []
    if any(item["source"] == "missing_subject_zero" for item in selected[:8]):
        warnings.append("반영과목 8개 미만: 공식요강 p.30에 따라 부족 과목은 0점 처리")
    if practical_score != practical_full:
        warnings.append("실기점수는 입력 practical_score를 사용함")

    return result_cls(
        "ready",
        "극동대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        record,
        400.0,
        practical_full,
        total,
        avg_grade,
        selected,
        FORMULA_KEY,
        evidence,
        warnings,
    )
