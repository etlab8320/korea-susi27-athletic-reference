#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Tuple

UNIVERSITY = "한국체육대학교"
FORMULA_KEY = "KNSU_2027_OFFICIAL_STAGE_SCORE"


def _load(value: Any, default: Dict[str, Any]) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not value:
        return default
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default
    return parsed if isinstance(parsed, dict) else default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace("%", "").strip())
    except (TypeError, ValueError):
        return default


def _allowed_categories(score_logic: Dict[str, Any]) -> set[str]:
    flags = score_logic.get("subject_flags") or {}
    allowed = {name for name, flag in flags.items() if str(flag).upper() == "O"}
    return allowed or {"국어", "영어", "수학", "사회", "과학", "한국사", "체육", "예술", "기타"}


def _converted_grade(subject: Any) -> int:
    rank_grade = getattr(subject, "rank_grade", None)
    if rank_grade:
        return max(1, min(9, int(rank_grade)))
    achievement = str(getattr(subject, "achievement", "") or "").upper()
    return {"A": 2, "B": 5, "C": 8}.get(achievement, 9)


def _subject_in_scope(subject: Any, attendance: Dict[str, Any]) -> bool:
    try:
        grade = int(getattr(subject, "grade", 0) or 0)
        semester = int(getattr(subject, "semester", 0) or 0)
    except (TypeError, ValueError):
        return True
    if grade < 3:
        return True
    if grade > 3:
        return False
    if semester <= 1:
        return True
    return _truthy(attendance.get("include_grade3_semester2")) or _truthy(attendance.get("is_graduate"))


def _year_weight(score_logic: Dict[str, Any], grade: int) -> float:
    weights = score_logic.get("semester_weights") or {}
    return _to_float(weights.get(f"{grade}학년"), 0.0)


def _average_grade(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
    score_logic: Dict[str, Any],
    attendance: Dict[str, Any],
) -> Tuple[int, float, List[Dict[str, Any]]]:
    allowed = _allowed_categories(score_logic)
    selected: List[Dict[str, Any]] = []
    for subject in transcript:
        if not _subject_in_scope(subject, attendance):
            continue
        category = normalize_category(getattr(subject, "category", ""))
        if category not in allowed:
            continue
        grade = _converted_grade(subject)
        credit = _to_float(getattr(subject, "credit", 0), 0)
        if credit <= 0:
            continue
        selected.append({
            "subject": getattr(subject, "subject", ""),
            "category": category,
            "grade_year": int(getattr(subject, "grade", 0) or 0),
            "semester": int(getattr(subject, "semester", 0) or 0),
            "credit": credit,
            "converted_grade": grade,
        })
    if not selected:
        return 9, 9.0, []
    weighted_sum = 0.0
    weight_sum = 0.0
    for year in (1, 2, 3):
        year_subjects = [item for item in selected if item["grade_year"] == year]
        if not year_subjects:
            continue
        credit_sum = sum(item["credit"] for item in year_subjects)
        year_average = sum(item["converted_grade"] * item["credit"] for item in year_subjects) / credit_sum
        year_weight = _year_weight(score_logic, year) or 1.0
        weighted_sum += year_average * year_weight
        weight_sum += year_weight
    average = weighted_sum / weight_sum if weight_sum else 9.0
    rounded_grade = max(1, min(9, int(round(average))))
    return rounded_grade, round(average, 6), selected


def _attendance_score(attendance_logic: Dict[str, Any], attendance: Dict[str, Any]) -> float:
    table = attendance_logic.get("score_table") or {}
    absent = _to_float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)))
    late = _to_float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)))
    early = _to_float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)))
    result = _to_float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)))
    days = absent + int((late + early + result) // 3)
    bands = [
        (2, table.get("0~2일")),
        (6, table.get("3~6일")),
        (15, table.get("7~15일")),
        (30, table.get("16~30일")),
    ]
    for limit, value in bands:
        if days <= limit:
            return _to_float(value)
    return _to_float(table.get("31일 이상"))


def _interview_score(score_logic: Dict[str, Any]) -> float:
    weights = score_logic.get("stage_weights") or {}
    return _to_float(weights.get("stage2_interview")) * 10.0


def _component_score(attendance: Dict[str, Any], key: str, full_score: float) -> float:
    if full_score <= 0:
        return 0.0
    return _to_float(attendance.get(key), full_score)


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "y", "yes", "o", "있음"}


def _measure_to_int(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _school_violence_measure(attendance: Dict[str, Any]) -> int | None:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    values = raw if isinstance(raw, list) else [raw]
    measures = [_measure_to_int(value) for value in values]
    measures = [measure for measure in measures if measure is not None]
    return max(measures) if measures else None


def _school_violence_deduction(measure: int | None) -> Tuple[float, bool]:
    if measure is None:
        return 0.0, False
    if measure >= 5:
        return 0.0, True
    if measure >= 4:
        return 20.0, False
    if measure >= 3:
        return 10.0, False
    if measure >= 1:
        return 5.0, False
    return 0.0, False


def calc_knsu_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    formula_result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    score_logic = _load(row.get("score_logic_json"), {})
    attendance_logic = _load(row.get("attendance_logic_json"), {})
    practical = _load(row.get("practical_events_json"), {})
    grade_points = {int(k): _to_float(v) for k, v in (score_logic.get("grade_points") or {}).items() if str(v) != ""}
    rank_grade = attendance.get("knsu_stage_rank_grade") or attendance.get("한국체대_단계등급")
    if rank_grade:
        grade = max(1, min(9, int(rank_grade)))
        average = float(grade)
        selected: List[Dict[str, Any]] = []
    else:
        grade, average, selected = _average_grade(transcript, normalize_category, score_logic, attendance)

    track = row.get("admission_track", "")
    record_score = grade_points.get(grade)
    if record_score is None:
        return formula_result_cls("missing_input", UNIVERSITY, row.get("department", ""), track, None, None, None, None, average, selected, FORMULA_KEY, [], ["한국체육대 등급점수표가 비어 있음"])

    record_full_score = grade_points.get(1, record_score)
    practical_full_score = _to_float(practical.get("practical_full_score"))
    if practical_full_score > 0 and _truthy(attendance.get("practical_absent")):
        return formula_result_cls(
            "knsu_practical_absent_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            track,
            round(record_score, 6),
            round(record_full_score, 6),
            round(practical_full_score, 6),
            None,
            average,
            selected,
            FORMULA_KEY,
            ["한국체육대학교 2027 수시모집요강 lines 4691-4693: 실기고사 전체 결시자는 0점 처리 후 불합격"],
            ["실기고사 전체 결시는 불합격"],
        )
    practical_score = _component_score(attendance, "practical_score", practical_full_score)
    warnings = ["교과성적우수자 2단계 학생부 점수는 공식 실질 반영점수표를 사용함"]
    department = row.get("department", "")
    if track == "국가보훈대상자" or (track == "교과성적우수자" and department == "사회체육학과"):
        attendance_point = _attendance_score(attendance_logic, attendance)
        record_score += attendance_point
        record_full_score += _to_float(attendance_logic.get("attendance_full_score"))
        warnings = ["공식 교과점수와 출결 비교과점수를 합산하는 학생부 100% 구조"]
    interview_full_score = _interview_score(score_logic)
    if interview_full_score > 0 and _truthy(attendance.get("interview_absent")):
        return formula_result_cls(
            "knsu_interview_absent_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            track,
            round(record_score, 6),
            round(record_full_score, 6),
            round(practical_full_score + interview_full_score, 6),
            None,
            average,
            selected,
            FORMULA_KEY,
            ["한국체육대학교 2027 수시모집요강 lines 5055-5060: 면접고사 불참자는 불합격"],
            ["면접고사 불참은 불합격"],
        )
    interview_score = _component_score(attendance, "interview_score", interview_full_score)
    other_full_score = practical_full_score + interview_full_score
    total = record_score + practical_score + interview_score
    violence_measure = _school_violence_measure(attendance)
    violence_deduction, violence_ineligible = _school_violence_deduction(violence_measure)
    if violence_ineligible:
        selected.append({"category": "학교폭력", "subject": f"{violence_measure}호 부적격", "point": None})
        return formula_result_cls(
            "knsu_school_violence_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            track,
            round(record_score, 6),
            round(record_full_score, 6),
            round(other_full_score, 6),
            None,
            average,
            selected,
            FORMULA_KEY,
            ["한국체육대학교 2027 수시모집요강 lines 4615/5153/5330: 학교폭력 5~9호는 부적격 처리"],
            ["학교폭력 조치사항 5~9호는 부적격"],
        )
    if violence_deduction:
        total = max(0.0, total - violence_deduction)
        selected.append({"category": "학교폭력", "subject": f"{violence_measure}호 총점 감점", "point": -violence_deduction})
    evidence = [
        "한국체육대학교 2027 수시모집요강 lines 4493-4556: 교과성적우수자 전형요소 및 배점",
        "한국체육대학교 2027 수시모집요강 lines 4600-4611: 교과성적우수자 2단계 학생부 실질 반영점수표",
        "한국체육대학교 2027 수시모집요강 lines 4615/5153/5330: 학교폭력 조치사항 감점 및 부적격",
        "한국체육대학교 2027 수시모집요강 lines 4691-4693: 실기고사 전체 결시 불합격",
        "한국체육대학교 2027 수시모집요강 lines 5161-5221: 국가보훈대상자 학교생활기록부/실기/면접 배점표",
        "한국체육대학교 2027 수시모집요강 lines 6462-6558: 비교과 출결 반영방법 및 등급표",
    ]
    return formula_result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        track,
        round(record_score, 6),
        round(record_full_score, 6),
        round(other_full_score, 6),
        round(total, 6),
        average,
        selected,
        FORMULA_KEY,
        evidence,
        warnings,
    )
