#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""영남대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


YEUNGNAM_GROUPS = {"국어", "영어", "한국사", "사회"}


def _d(value: float) -> Decimal:
    return Decimal(str(value))


def _trunc2(value: float) -> float:
    return float(_d(value).quantize(Decimal("0.01"), rounding=ROUND_DOWN))


def _round2(value: float) -> float:
    return float(_d(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _semester_lte(item: Any, limit: Tuple[int, int]) -> bool:
    return (int(item.grade), int(item.semester)) <= limit


def _attendance_days(attendance: Dict[str, Any]) -> int:
    return int(float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0))


def _attendance_score(days: int, track_key: str) -> float:
    tables = {
        "general": [(0, 2, 40.0), (3, 6, 39.0), (7, 12, 38.0), (13, 20, 35.0), (21, 30, 30.0)],
        "sports_practical": [(0, 2, 16.0), (3, 6, 15.6), (7, 12, 15.2), (13, 20, 14.0), (21, 30, 12.0)],
    }
    for start, end, score in tables[track_key]:
        if start <= days <= end:
            return score
    return 0.0


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    measures = attendance.get("school_violence_measures")
    if measures is None:
        measures = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(measures, list):
        measures = [measures]
    parsed = [int(value) for value in (_to_float_or_none(item) for item in measures) if value is not None]
    if not parsed:
        return 0.0
    highest = max(parsed)
    if highest >= 8:
        return 50.0
    if highest >= 4:
        return 20.0
    if highest >= 1:
        return 5.0
    return 0.0


def _effort_score(attendance: Dict[str, Any], track_key: str) -> Tuple[float, str, List[str]]:
    grade = str(
        attendance.get("course_completion_effort_grade")
        or attendance.get("교과이수노력등급")
        or "A"
    ).strip().upper()
    tables = {
        "general": {"A": 40.0, "B": 34.0, "C": 32.0},
        "sports_practical": {"A": 16.0, "B": 13.6, "C": 12.8},
    }
    warnings: List[str] = []
    if grade not in tables[track_key]:
        warnings.append(f"교과이수노력 등급 {grade!r} 미지원: C점수로 보수 처리")
        grade = "C"
    if "course_completion_effort_grade" not in attendance and "교과이수노력등급" not in attendance:
        warnings.append("교과이수노력 등급 미입력: 샘플 검산은 A 만점으로 계산, 실제 상담 계산은 등급 입력 필요")
    return tables[track_key][grade], grade, warnings


def _select_subjects(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], float, float, List[str]]:
    regular: List[Dict[str, Any]] = []
    career_pool: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for item in transcript:
        if not _semester_lte(item, (3, 1)):
            continue
        group = normalize_category(item.category)
        if group not in YEUNGNAM_GROUPS:
            continue
        if item.rank_grade is not None:
            regular.append({
                "grade": item.grade,
                "semester": item.semester,
                "category": group,
                "subject": item.subject,
                "credit": float(item.credit or 1),
                "rank_grade": int(item.rank_grade),
            })
            continue
        achievement = str(item.achievement or "").strip().upper()
        if achievement in {"A", "B", "C"}:
            career_pool.append({
                "grade": item.grade,
                "semester": item.semester,
                "category": group,
                "subject": item.subject,
                "credit": float(item.credit or 1),
                "achievement": achievement,
                "converted_grade": {"A": 1, "B": 3, "C": 5}[achievement],
            })

    credit_sum = sum(x["credit"] for x in regular)
    if credit_sum <= 0:
        return regular, career_pool, 9.0, 5.0, ["공통/일반선택 석차등급 과목 없음"]

    regular_avg = _trunc2(sum(x["rank_grade"] * x["credit"] for x in regular) / credit_sum)
    career_pool.sort(key=lambda x: x["converted_grade"])
    selected_career = career_pool[:3]
    if len(selected_career) < 3:
        fallback = min(regular_avg, 5.0)
        for idx in range(3 - len(selected_career)):
            selected_career.append({
                "category": "진로선택보정",
                "subject": f"부족 진로선택 보정 {idx + 1}",
                "credit": 0,
                "converted_grade": fallback,
                "source": "공식요강: 진로선택 3과목 미만 시 전 학년 석차등급 적용(5등급 초과는 5)",
            })
    career_avg = _trunc2(sum(float(x["converted_grade"]) for x in selected_career) / 3)
    return regular, selected_career, regular_avg, career_avg, warnings


def calc_yeungnam_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    department = row.get("department", "")
    track = row.get("admission_track", "")
    if department == "체육학전공" and "실기" in track:
        track_key = "sports_practical"
        formula_key = "YEUNGNAM_2027_SPORTS_PRACTICAL_COURSE288_ATT16_EFFORT16_PRACTICAL480"
        course_base, course_coef = 240.0, 3.2
        career_base, career_coef = 12.8, 0.32
        practical_full = 480.0
    else:
        track_key = "general"
        formula_key = "YEUNGNAM_2027_GENERAL_COURSE720_ATT40_EFFORT40"
        course_base, course_coef = 600.0, 8.0
        career_base, career_coef = 32.0, 0.8
        practical_full = 0.0

    regular, career, regular_avg, career_avg, warnings = _select_subjects(transcript, normalize_category)
    if not regular:
        return result_cls("missing_plugin", "영남대학교", department, track, None, None, practical_full, None, None, [], formula_key, ["영남대 2027 수시모집요강 p.50~54"], warnings)

    if regular_avg >= 9.0:
        course_score = 0.0
        career_score = 0.0
    else:
        course_score = _round2(course_base + course_coef * (11 - regular_avg))
        career_score = _round2(career_base + career_coef * (11 - career_avg))
    days = _attendance_days(attendance)
    att_score = _attendance_score(days, track_key)
    effort, effort_grade, effort_warnings = _effort_score(attendance, track_key)
    warnings.extend(effort_warnings)
    violence_deduction = _school_violence_deduction(attendance)

    record = _round2(course_score + career_score + att_score + effort)
    record_full = _round2(course_base + course_coef * 10 + career_base + career_coef * 10 + _attendance_score(0, track_key) + _effort_score({"course_completion_effort_grade": "A"}, track_key)[0])
    selected = regular + career + [
        {"category": "공통/일반 평균", "subject": "전 학년 석차등급", "point": regular_avg},
        {"category": "진로선택 평균", "subject": "진로선택 환산등급", "point": career_avg},
        {"category": "출결", "subject": f"미인정 결석 {days}일", "point": att_score},
        {"category": "교과이수노력", "subject": effort_grade, "point": effort},
    ]
    if violence_deduction:
        selected.append({"category": "학교폭력", "subject": "학교폭력 감점", "point": -violence_deduction})
    evidence = [
        "영남대학교 2027 수시모집요강 p.7: 모집인원 체육학전공 실기 38명, 특수체육교육과 일반학생 8명",
        "p.27: 체육학전공 실기 제자리멀리뛰기 225점, 사이드스텝 225점, 기본점수 30점, 계 480점",
        "p.50~51: 교과 90%(공통/일반 85%, 진로 5%), 출결 5%, 교과이수노력 5%; 예체능 반영교과 국어/영어/한국사/사회",
        "p.51: 일반학생 교과=600+8*(11-석차등급), 진로=32+0.8*(11-진로환산등급); 체육학전공 실기 교과=240+3.2*(11-석차등급), 진로=12.8+0.32*(11-진로환산등급)",
        "p.54: 출결 및 교과이수노력 등급별 점수표",
        "p.54: 학교폭력 조치사항은 최고 호수 1개만 5/20/50점 감점",
    ]
    total = max(0.0, record + practical_full - violence_deduction)
    return result_cls("ready", "영남대학교", department, track, record, record_full, practical_full, _round2(total), regular_avg, selected, formula_key, evidence, warnings[:20])


def _to_float_or_none(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
