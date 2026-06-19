#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""경남대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "경남대학교"
PDF_PATH = "source_files/pdfs_official/경남대학교/2027_경남대학교_수시모집요강.pdf"
FORMULA_KEY = "KYUNGNAM_2027_OFFICIAL_RECORD_INTERVIEW_PRACTICAL"
NON_CALC_KEY = "KYUNGNAM_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"
REFLECTED_GROUPS = {"국어", "수학", "영어", "한국사", "사회", "과학"}
GRADE_POINTS = {1: 100.0, 2: 96.0, 3: 89.0, 4: 77.0, 5: 60.0, 6: 40.0, 7: 23.0, 8: 11.0, 9: 0.0}
CAREER_GRADES = {"A": 1, "B": 3, "C": 5}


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


def _within_semester_limit(item: Any, attendance: Dict[str, Any]) -> bool:
    grade = _to_int(getattr(item, "grade", 0))
    semester = _to_int(getattr(item, "semester", 0))
    include_grade3_semester2 = bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))
    limit = (3, 2) if include_grade3_semester2 else (3, 1)
    return (grade, semester) <= limit


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    normalized = normalize_category(raw)
    if normalized in REFLECTED_GROUPS:
        return normalized
    if "영어" in raw:
        return "영어"
    if "역사" in raw or "도덕" in raw:
        return "사회"
    return "기타"


def _rank_candidate(item: Any, normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> Dict[str, Any] | None:
    if not _within_semester_limit(item, attendance) or getattr(item, "rank_grade", None) is None:
        return None
    rank = _to_int(getattr(item, "rank_grade", None), -1)
    group = _group(item, normalize_category)
    if rank not in GRADE_POINTS or group not in REFLECTED_GROUPS:
        return None
    return {
        "grade": _to_int(getattr(item, "grade", 0)),
        "semester": _to_int(getattr(item, "semester", 0)),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "converted_grade": rank,
        "point": GRADE_POINTS[rank],
        "source": "rank_grade",
    }


def _career_candidate(item: Any, normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> Dict[str, Any] | None:
    if not _within_semester_limit(item, attendance):
        return None
    achievement = str(getattr(item, "achievement", "") or "").strip().upper()
    group = _group(item, normalize_category)
    if achievement not in CAREER_GRADES or group not in REFLECTED_GROUPS:
        return None
    grade = CAREER_GRADES[achievement]
    return {
        "grade": _to_int(getattr(item, "grade", 0)),
        "semester": _to_int(getattr(item, "semester", 0)),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "converted_grade": grade,
        "achievement": achievement,
        "point": GRADE_POINTS[grade],
        "source": "career_achievement",
    }


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for item in transcript:
        rank = _rank_candidate(item, normalize_category, attendance)
        if rank is not None:
            regular.append(rank)
        career_item = _career_candidate(item, normalize_category, attendance)
        if career_item is not None:
            career.append(career_item)
    regular.sort(key=lambda row: (-float(row["point"]), row["subject"]))
    career.sort(key=lambda row: (-float(row["point"]), row["subject"]))
    candidates = regular + career[:2]
    candidates.sort(key=lambda row: (-float(row["point"]), row["source"], row["subject"]))
    return candidates[:10]


def _blocked(row: Dict[str, Any], result_cls: Any, selected: List[Dict[str, Any]]) -> Any:
    return result_cls(
        "kyungnam_transcript_detail_unavailable",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        selected,
        "KYUNGNAM_2027_NEEDS_REFLECTED_SUBJECTS",
        [f"경남대학교 2027 수시모집요강 공식 원문: {PDF_PATH}"],
        ["반영교과 내 석차등급 또는 A/B/C 진로선택 입력이 없어 추정 계산하지 않음"],
    )


def _course_score(selected: List[Dict[str, Any]], course_full: float, course_min: float) -> float:
    ratio = sum(float(item["point"]) for item in selected) / (len(selected) * 100.0)
    return _round(course_min + (course_full - course_min) * ratio, "0.001")


def _attendance_days(attendance: Dict[str, Any]) -> int:
    days = _to_int(attendance.get("unexcused_absence_days", attendance.get("미인정결석", attendance.get("무단결석", 0))))
    return max(0, days)


def _attendance_score(days: int, attendance_full: float, attendance_min: float) -> float:
    if days >= 30:
        return attendance_min
    return _round(attendance_min + (attendance_full - attendance_min) * (30.0 - days) / 30.0, "0.001")


def _practical_score(attendance: Dict[str, Any], practical_full: float) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _to_float(attendance.get("practical_score"))
    if attendance.get("practical_raw_score") not in (None, ""):
        return _to_float(attendance.get("practical_raw_score"))
    return practical_full


def _interview_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("interview_score") not in (None, ""):
        return _to_float(attendance.get("interview_score"))
    return 400.0


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    if attendance.get("school_violence_deduction") not in (None, ""):
        return _to_float(attendance.get("school_violence_deduction"))
    measure = _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))
    deduction = 0.0
    if 4 <= measure <= 5:
        deduction = 3.0
    elif 6 <= measure <= 7:
        deduction = 5.0
    elif measure >= 8:
        deduction = 20.0
    cumulative = attendance.get("school_violence_cumulative", attendance.get("학교폭력누적", False))
    if cumulative in (True, "true", "True", "1", 1):
        deduction += 10.0
    return deduction


def _track_config(row: Dict[str, Any]) -> Tuple[float, float, float, float, float, str]:
    track = str(row.get("admission_track", "") or "")
    if track == "체육교육과":
        return 540.0, 324.0, 60.0, 36.0, 400.0, "physical_education"
    if track == "일반면접":
        return 900.0, 720.0, 100.0, 80.0, 400.0, "interview"
    return 900.0, 720.0, 100.0, 80.0, 0.0, "record_only"


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    evidence = [
        f"경남대학교 2027 수시모집요강 공식 원문: {PDF_PATH}",
        "학생부종합 일반전형은 학교생활기록부 기반 서류 정성평가 100%로 정량 교과점수 자동 산출 대상이 아님",
    ]
    return result_cls("non_calculation_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], NON_CALC_KEY, evidence, [])


def calc_kyungnam_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    track = str(row.get("admission_track", "") or "")
    if track == "학생부종합":
        return _non_calculation(row, result_cls)
    if track not in {"일반", "지역인재", "일반면접", "체육교육과"}:
        return result_cls("kyungnam_unknown_track", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [], ["지원하지 않는 전형명"])

    selected = _select_subjects(transcript, normalize_category, attendance)
    if not selected:
        return _blocked(row, result_cls, selected)

    course_full, course_min, attendance_full, attendance_min, practical_full, mode = _track_config(row)
    course = _course_score(selected, course_full, course_min)
    days = _attendance_days(attendance)
    attendance_point = _attendance_score(days, attendance_full, attendance_min)
    base_record = _round(course + attendance_point)
    practical_score = _practical_score(attendance, practical_full)
    deduction = _school_violence_deduction(attendance)

    record_full = course_full + attendance_full
    record_score = base_record
    total = base_record + practical_score
    if mode == "interview":
        record_full = 600.0
        record_score = _round(base_record * 0.6)
        practical_score = _interview_score(attendance)
        total = record_score + practical_score

    final_total = _round(total - deduction)
    selected_summary = list(selected)
    selected_summary.extend([
        {"category": "교과", "subject": f"교과 최고 {course_full:g}/최저 {course_min:g} 환산", "point": course},
        {"category": "출결", "subject": f"미인정 결석 {days}일", "point": attendance_point},
    ])
    if mode == "interview":
        selected_summary.append({"category": "면접", "subject": "2단계 면접고사 400점 만점", "point": practical_score})
    elif practical_full:
        selected_summary.append({"category": "실기", "subject": "체육교육과 실기 4종목 400점 만점", "point": practical_score})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})

    avg_grade = _round(sum(float(item["converted_grade"]) for item in selected) / len(selected), "0.000001")
    evidence = [
        f"경남대학교 2027 수시모집요강 공식 원문: {PDF_PATH}",
        "p.49-p.50: 반영교과 상위 10과목, 진로선택 최대 2과목 A=1/B=3/C=5, 등급별 반영점수와 교과 산출식",
        "p.50: 전 학년 미인정 결석만 반영, 30일 이상 최저점, 출결 최저점+(최고점-최저점)*(30-결석일수)/30",
        "일반/지역인재: 교과 900+출결 100=1000, 일반면접: 1단계 학생부100 후 2단계 1단계성적600+면접400",
        "체육교육과: 교과 540+출결 60+실기 400=1000, 실기 100m/공던지기/지그재그런/제자리멀리뛰기 각 100",
        "학교폭력: 1-3호 미반영, 4-5호 3점, 6-7호 5점, 8-9호 20점, 누적 10점 추가 감점",
    ]
    warnings = []
    if mode == "interview":
        warnings.append("practical_full_score 필드에 면접 만점 400점을 보관")
    return result_cls("ready", UNIVERSITY, row.get("department", ""), track, record_score, record_full, practical_full, final_total, avg_grade, selected_summary, FORMULA_KEY, evidence, warnings)
