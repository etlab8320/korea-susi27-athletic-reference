#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""단국대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "단국대학교"
PDF_PATH = "source_files/pdfs_official/단국대학교/2027_단국대학교_수시모집요강.pdf"
FORMULA_KEY = "DANKOOK_2027_OFFICIAL_COURSE_ATTENDANCE_PRACTICAL"
INELIGIBLE_KEY = "DANKOOK_2027_SCHOOL_VIOLENCE_INELIGIBLE"
GRADE_POINTS = {1: 100.0, 2: 99.0, 3: 98.0, 4: 97.0, 5: 96.0, 6: 95.0, 7: 70.0, 8: 40.0, 9: 0.0}
CAREER_GRADES = {"A": 1, "B": 3, "C": 5}
PE_GROUPS = {"국어", "영어", "사회", "한국사"}
GENERAL_GROUPS = {"국어", "영어", "수학", "사회", "한국사", "과학"}


def _round(value: float, places: str = "0.01") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    return int(_to_float(value, float(default)))


def _is_graduate(attendance: Dict[str, Any]) -> bool:
    if attendance.get("is_graduate") not in (None, ""):
        return bool(attendance.get("is_graduate"))
    status = str(attendance.get("graduation_status", "") or "").lower()
    return status in {"graduate", "graduated", "졸업", "졸업자"}


def _within_reflection_semester(item: Any, attendance: Dict[str, Any]) -> bool:
    limit = (3, 2) if _is_graduate(attendance) else (3, 1)
    return (_to_int(getattr(item, "grade", 0)), _to_int(getattr(item, "semester", 0))) <= limit


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    normalized = normalize_category(raw)
    if normalized in GENERAL_GROUPS:
        return normalized
    if "역사" in raw or "도덕" in raw:
        return "사회"
    return "기타"


def _allowed_groups(row: Dict[str, Any]) -> set[str]:
    if row.get("department") == "체육교육과":
        return GENERAL_GROUPS
    return PE_GROUPS


def _candidate(item: Any, allowed: set[str], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> Dict[str, Any] | None:
    if not _within_reflection_semester(item, attendance):
        return None
    group = _group(item, normalize_category)
    if group not in allowed:
        return None
    rank = getattr(item, "rank_grade", None)
    source = "rank_grade"
    if rank is None:
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if achievement not in CAREER_GRADES:
            return None
        rank = CAREER_GRADES[achievement]
        source = "career_achievement"
    rank_int = _to_int(rank, -1)
    if rank_int not in GRADE_POINTS:
        return None
    credit = _to_float(getattr(item, "credit", 1), 1.0)
    if credit <= 0:
        return None
    return {
        "grade": _to_int(getattr(item, "grade", 0)),
        "semester": _to_int(getattr(item, "semester", 0)),
        "category": "사회" if group == "한국사" else group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": credit,
        "converted_grade": rank_int,
        "point": GRADE_POINTS[rank_int],
        "source": source,
    }


def _select_subjects(row: Dict[str, Any], transcript: List[Any], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    allowed = _allowed_groups(row)
    rows = []
    for item in transcript:
        candidate = _candidate(item, allowed, normalize_category, attendance)
        if candidate is not None:
            rows.append(candidate)
    return rows


def _blocked(row: Dict[str, Any], result_cls: Any, selected: List[Dict[str, Any]]) -> Any:
    return result_cls(
        "dankook_transcript_detail_unavailable",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        selected,
        "DANKOOK_2027_NEEDS_REFLECTED_SUBJECTS",
        [f"단국대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}"],
        ["반영교과 산출 가능 과목이 없어 추정 계산하지 않음"],
    )


def _course_score(selected: List[Dict[str, Any]], course_full: float) -> Tuple[float, float]:
    credit_sum = sum(float(item["credit"]) for item in selected)
    average = sum(float(item["point"]) * float(item["credit"]) for item in selected) / credit_sum
    return _round(average / 100.0 * course_full), _round(average, "0.0001")


def _attendance_days(attendance: Dict[str, Any]) -> int:
    return max(0, _to_int(attendance.get("unexcused_absence_days", attendance.get("미인정결석", attendance.get("무단결석", 0)))))


def _attendance_base(days: int) -> float:
    if days <= 5:
        return 100.0
    if days <= 10:
        return 98.0
    if days <= 15:
        return 94.0
    if days <= 20:
        return 80.0
    if days <= 30:
        return 60.0
    return 0.0


def _attendance_score(days: int, attendance_full: float) -> float:
    return _round(_attendance_base(days) / 100.0 * attendance_full)


def _practical_score(attendance: Dict[str, Any], practical_full: float) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _to_float(attendance.get("practical_score"))
    if attendance.get("practical_raw_score") not in (None, ""):
        return _round(_to_float(attendance.get("practical_raw_score")) / 100.0 * practical_full)
    return practical_full


def _track_config(row: Dict[str, Any]) -> Tuple[float, float, float]:
    track = str(row.get("admission_track", "") or "")
    department = str(row.get("department", "") or "")
    if track == "실기우수자" and department == "생활체육학과":
        return 150.0, 50.0, 800.0
    if track == "지역균형선발" and department == "체육교육과":
        return 650.0, 50.0, 300.0
    if track == "교과우수자":
        return 950.0, 50.0, 0.0
    return 0.0, 0.0, 0.0


def _school_violence_measure(attendance: Dict[str, Any]) -> int:
    return _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))


def _school_violence_deduction(row: Dict[str, Any], measure: int) -> float:
    if measure <= 3:
        return 0.0
    if row.get("admission_track") == "지역균형선발":
        return 0.0
    if measure <= 5:
        return 10.0
    if measure <= 7:
        return 30.0
    return 50.0


def _ineligible(row: Dict[str, Any], result_cls: Any, selected: List[Dict[str, Any]]) -> Any:
    evidence = [
        f"단국대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.81: 학생부교과(지역균형선발)는 학교폭력 4호 이상 지원 불가",
    ]
    return result_cls("dankook_school_violence_ineligible", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, selected, INELIGIBLE_KEY, evidence, ["학교폭력 조치사항으로 지원 불가"])


def calc_dankook_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    course_full, attendance_full, practical_full = _track_config(row)
    if course_full == 0:
        return result_cls("dankook_unknown_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], FORMULA_KEY, [], ["지원하지 않는 전형명"])

    selected = _select_subjects(row, transcript, normalize_category, attendance)
    if not selected:
        return _blocked(row, result_cls, selected)

    measure = _school_violence_measure(attendance)
    if row.get("admission_track") == "지역균형선발" and measure >= 4:
        return _ineligible(row, result_cls, selected)

    course, average_point = _course_score(selected, course_full)
    days = _attendance_days(attendance)
    attendance_point = _attendance_score(days, attendance_full)
    record = _round(course + attendance_point)
    practical = _practical_score(attendance, practical_full)
    deduction = _school_violence_deduction(row, measure)
    total = _round(record + practical - deduction)

    selected_summary = list(selected)
    selected_summary.extend([
        {"category": "교과", "subject": f"교과성적 {course_full:g}점 환산", "point": course, "average_grade_point": average_point},
        {"category": "출결", "subject": f"미인정 결석 {days}일", "point": attendance_point},
    ])
    if practical_full:
        selected_summary.append({"category": "실기", "subject": f"실기 {practical_full:g}점 환산", "point": practical})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})

    reflected_grade = _round(sum(float(item["converted_grade"]) for item in selected) / len(selected), "0.000001")
    evidence = [
        f"단국대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.25: 총점 1,000점, 지역균형 체육교육과 교과65+출결5+실기30, 실기우수자 실기80+교과15+출결5",
        "p.80: 반영교과, 반영교과 내 학생이수 전과목, 이수단위 가중 평균, 성취도 A=1/B=3/C=5",
        "p.80: 석차등급점수 1등급 100, 2등급 99, 3등급 98, 4등급 97, 5등급 96, 6등급 95, 7등급 70, 8등급 40, 9등급 0",
        "p.81: 전 모집단위(체육특기자 제외) 출결 0~5일 100, 6~10일 98, 11~15일 94, 16~20일 80, 21~30일 60, 31일 이상 0",
        "p.81: 학교폭력 학생부교과(지역균형 제외)/실기실적 4~5호 10점, 6~7호 30점, 8~9호 50점 감점; 지역균형 4호 이상 지원 불가",
    ]
    return result_cls("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record, course_full + attendance_full, practical_full, total, reflected_grade, selected_summary, FORMULA_KEY, evidence, [])
