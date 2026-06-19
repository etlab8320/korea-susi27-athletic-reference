#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""부산대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "부산대학교"
PDF_PATH = "source_files/pdfs_official/부산대학교/2027_부산대학교_수시모집요강.pdf"
FORMULA_KEY = "PUSAN_2027_OFFICIAL_COURSE_PRACTICAL_QUALITATIVE"
NON_CALC_KEY = "PUSAN_2027_SOCIAL_CONSIDERATION_NON_CALCULATION"
GRADE_POINTS = {1: 100.0, 2: 99.0, 3: 98.0, 4: 97.0, 5: 96.0, 6: 95.0, 7: 90.0, 8: 60.0, 9: 0.0}
REFLECTED_GROUPS = {"국어", "수학", "영어", "사회", "한국사", "과학"}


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


def _within_semester_limit(item: Any, include_grade3_semester2: bool = False) -> bool:
    limit = (3, 2) if include_grade3_semester2 else (3, 1)
    return (_to_int(getattr(item, "grade", 0)), _to_int(getattr(item, "semester", 0))) <= limit


def _include_grade3_semester2(attendance: Dict[str, Any]) -> bool:
    return bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    normalized = normalize_category(raw)
    if normalized in REFLECTED_GROUPS:
        return normalized
    if "역사" in raw or "도덕" in raw:
        return "사회"
    return "기타"


def _candidate(item: Any, normalize_category: Callable[[str], str], include_grade3_semester2: bool = False) -> Dict[str, Any] | None:
    if not _within_semester_limit(item, include_grade3_semester2) or getattr(item, "rank_grade", None) is None:
        return None
    group = _group(item, normalize_category)
    rank = _to_int(getattr(item, "rank_grade", None), -1)
    credit = _to_float(getattr(item, "credit", 1), 1.0)
    if group not in REFLECTED_GROUPS or rank not in GRADE_POINTS or credit <= 0:
        return None
    return {
        "grade": _to_int(getattr(item, "grade", 0)),
        "semester": _to_int(getattr(item, "semester", 0)),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": credit,
        "converted_grade": rank,
        "point": GRADE_POINTS[rank],
        "source": "rank_grade",
    }


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str], include_grade3_semester2: bool = False) -> List[Dict[str, Any]]:
    rows = []
    for item in transcript:
        candidate = _candidate(item, normalize_category, include_grade3_semester2)
        if candidate is not None:
            rows.append(candidate)
    return rows


def _blocked(row: Dict[str, Any], result_cls: Any, selected: List[Dict[str, Any]]) -> Any:
    return result_cls(
        "pusan_transcript_detail_unavailable",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        selected,
        "PUSAN_2027_NEEDS_RANK_GRADE_SUBJECTS",
        [f"부산대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}"],
        ["석차등급이 기재된 반영교과 과목이 없어 추정 계산하지 않음"],
    )


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    evidence = [
        f"부산대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.42: 학생부종합 사회배려자전형은 서류(학생부) 평가 100% 정성평가",
    ]
    return result_cls("non_calculation_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], NON_CALC_KEY, evidence, [])


def _track_config(row: Dict[str, Any]) -> Tuple[float, float, str]:
    track = str(row.get("admission_track", "") or "")
    department = str(row.get("department", "") or "")
    if department == "체육교육과" and track in {"실기", "농어촌학생", "저소득층학생"}:
        return 40.0, 60.0, "practical"
    if department == "스포츠과학과" and track == "학생부교과":
        return 80.0, 20.0, "academic_competency"
    return 0.0, 0.0, "unsupported"


def _course_score(selected: List[Dict[str, Any]], course_full: float) -> Tuple[float, float]:
    credit_sum = sum(float(item["credit"]) for item in selected)
    average = sum(float(item["point"]) * float(item["credit"]) for item in selected) / credit_sum
    score = _truncate(average * course_full / 100.0, "0.0001")
    return _round(score), _round(average, "0.000001")


def _component_score(attendance: Dict[str, Any], full_score: float) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    if attendance.get("practical_raw_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_raw_score"))))
    return full_score


def _school_violence_measure(attendance: Dict[str, Any]) -> int:
    return _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))


def _school_violence_deduction(row: Dict[str, Any], measure: int) -> float:
    if measure <= 0:
        return 0.0
    if measure <= 3:
        return 30.0
    if measure <= 5:
        return 60.0
    return 80.0


def calc_pusan_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    if row.get("admission_track") == "사회배려자":
        return _non_calculation(row, result_cls)

    course_full, other_full, mode = _track_config(row)
    if mode == "unsupported":
        return result_cls("pusan_unknown_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], FORMULA_KEY, [], ["지원하지 않는 전형명"])

    selected = _select_subjects(transcript, normalize_category, _include_grade3_semester2(attendance))
    if not selected:
        return _blocked(row, result_cls, selected)

    course, average_point = _course_score(selected, course_full)
    if mode == "practical":
        other_score = _component_score(attendance, other_full)
        warnings: List[str] = []
    else:
        other_score = other_full
        warnings = ["학업역량평가 20점은 정성평가라 실제 평가 전 알 수 없어 만점 기준으로 합산"]

    deduction = _school_violence_deduction(row, _school_violence_measure(attendance))
    total = _round(max(0.0, course + other_score - deduction))
    selected_summary = list(selected)
    selected_summary.append({"category": "교과", "subject": f"학생부 교과 {course_full:g}점 환산", "point": course, "average_grade_point": average_point})
    label = "실기" if mode == "practical" else "학업역량평가"
    selected_summary.append({"category": label, "subject": f"{label} {other_full:g}점", "point": other_score})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})

    reflected_grade = _round(sum(float(item["converted_grade"]) for item in selected) / len(selected), "0.000001")
    evidence = [
        f"부산대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.6: 모든 전형 최고점 100점/최저점 0점, 체육교육과 실기/농어촌/저소득 1단계 학생부교과100 후 2단계 실기60+1단계성적40",
        "p.29/p.32: 학생부교과 및 농어촌학생 학생부교과80+학업역량평가20",
        "p.60: 졸업예정자는 3학년 1학기까지, 졸업자는 3학년 2학기까지 반영",
        "p.60: 반영교과 국어/수학/영어/사회/과학/한국사, 석차등급 기재 과목만, 이수학점 가중평균",
        "p.60: 등급점수 1=100,2=99,3=98,4=97,5=96,6=95,7=90,8=60,9=0",
        "p.68: 체육교육과 실기 4종목 각 15점, 총 60점, 기본점수 16점",
        "p.75: 학교폭력 정량평가 제1~3호 30점, 제4~5호 60점, 제6~9호 80점 감점",
    ]
    return result_cls("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), course, course_full, other_full, total, reflected_grade, selected_summary, FORMULA_KEY, evidence, warnings)
