#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""계명대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Callable, Dict, List, Optional, Tuple


CAREER_GRADE = {"A": 1, "B": 2, "C": 3}
REGION_CAREER_GROUPS = {"국어", "수학", "영어", "사회", "과학"}


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value or "{}")
    return {}


def _round(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def _is_before_3_1(item: Any) -> bool:
    return (int(item.grade), int(item.semester)) <= (3, 1)


def _grade_points(score: Dict[str, Any]) -> Dict[int, float]:
    return {int(k): float(v) for k, v in (score.get("grade_points") or {}).items() if str(k).isdigit() and v not in ("", None)}


def _allowed_groups(score: Dict[str, Any]) -> set[str]:
    flags = score.get("subject_flags") or {}
    return {key for key, value in flags.items() if value == "O"}


def _weighted(items: List[Dict[str, Any]]) -> Tuple[float, float]:
    credits = sum(float(item["credit"]) for item in items)
    if credits <= 0:
        return 0.0, 9.0
    score = sum(float(item["point"]) * float(item["credit"]) for item in items) / credits
    grade = sum(float(item["converted_grade"]) * float(item["credit"]) for item in items) / credits
    return _round(score), _round(grade)


def _regular_candidates(
    transcript: List[Any],
    allowed: set[str],
    points: Dict[int, float],
    normalize_category: Callable[[str], str],
) -> List[Dict[str, Any]]:
    selected = []
    for item in transcript:
        if not _is_before_3_1(item) or item.rank_grade is None:
            continue
        group = normalize_category(item.category)
        if group == "한국사":
            group = "사회"
        if group not in allowed:
            continue
        grade = int(item.rank_grade)
        selected.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(item.credit or 1),
            "converted_grade": grade,
            "point": points[grade],
            "source": "regular_rank_grade",
        })
    return selected


def _top_three_groups(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_group: Dict[str, List[Dict[str, Any]]] = {}
    for item in items:
        by_group.setdefault(str(item["category"]), []).append(item)
    ranked = []
    for group, values in by_group.items():
        score, _ = _weighted(values)
        ranked.append((score, group))
    groups = {group for _, group in sorted(ranked, reverse=True)[:3]}
    return [item for item in items if item["category"] in groups]


def _career_candidates(
    transcript: List[Any],
    points: Dict[int, float],
    normalize_category: Callable[[str], str],
    region: bool,
) -> List[Dict[str, Any]]:
    selected = []
    for item in transcript:
        if not _is_before_3_1(item):
            continue
        achievement = str(item.achievement or "").strip().upper()
        if achievement not in CAREER_GRADE:
            continue
        group = normalize_category(item.category)
        if group == "한국사":
            group = "사회"
        if group not in REGION_CAREER_GROUPS:
            continue
        grade = CAREER_GRADE[achievement]
        selected.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": min(float(item.credit or 1), 3.0),
            "converted_grade": grade,
            "achievement": achievement,
            "point": points[grade],
            "source": "career_achievement",
        })
    if region:
        return selected
    return sorted(selected, key=lambda x: (-float(x["point"]), -float(x["credit"])))[:3]


def _attendance_days(attendance: Dict[str, Any]) -> int:
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0)
    late = float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)) or 0)
    leave = float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)) or 0)
    result = float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)) or 0)
    return int(absent + ((late + leave + result) // 3))


def _attendance_score(row: Dict[str, Any], attendance: Dict[str, Any]) -> float:
    att = _json_field(row, "attendance_logic_json")
    full = float(att.get("attendance_full_score") or 0)
    if full <= 0:
        return 0.0
    scale = full / 20.0
    return _round(max(full - _attendance_days(attendance) * scale, 0.0))


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    return result_cls(
        "non_calculation_track",
        "계명대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        [],
        "KEIMYUNG_2027_NON_CALCULATION_TRACK",
        ["계명대학교 2027 수시모집요강 p.6: 학생부종합 일반/지역/농어촌은 서류 100%"],
        ["non_calculation_track"],
    )


def calc_keimyung_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    score = _json_field(row, "score_logic_json")
    if row.get("q_status") == "non_calculation_track" or score.get("calculation_scope") == "non_calculation_track":
        return _non_calculation(row, result_cls)

    points = _grade_points(score)
    if not points:
        return result_cls("missing_grade_points", "계명대학교", row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], "KEIMYUNG_2027_MISSING_GRADE_POINTS", [], ["missing_grade_points"])

    stage = score.get("stage_weights") or {}
    region = stage.get("stage2_career") not in ("", None, "0")
    allowed = _allowed_groups(score)
    regular = _top_three_groups(_regular_candidates(transcript, allowed, points, normalize_category))
    career = _career_candidates(transcript, points, normalize_category, region)
    warnings: List[str] = []
    if not regular:
        warnings.append("반영 가능한 석차등급 과목 없음")

    if region:
        course, avg_grade = _weighted(regular)
        career_score, _ = _weighted(career)
        if not career:
            career_score = course
            warnings.append("진로선택 과목 없음: 공식요강의 일반전형 동일 방식 fallback 적용")
        record = _round(course + career_score + _attendance_score(row, attendance))
        record_full = 100.0
    else:
        course, avg_grade = _weighted(regular + career)
        record_full = float(stage.get("stage2_record") or 0) + float(stage.get("stage2_attendance") or 0)
        record = _round(course + _attendance_score(row, attendance))
        interview = float(stage.get("stage2_interview") or 0)
        if interview > 0:
            stage_record = float(stage.get("stage2_record") or 0)
            record = _round(record * stage_record / 100.0)
            record_full = stage_record

    practical = float((_json_field(row, "practical_events_json")).get("practical_full_score") or 0)
    other = 0.0 if region else float(stage.get("stage2_interview") or stage.get("stage2_other") or 0)
    total = _round(record + practical + other)
    evidence = [
        "계명대학교 2027 수시모집요강 p.6/p.42: 지역전형 교과40+진로선택40+출결20, 그 외 학생부교과/실기실적 교과80+출결20.",
        "p.42: 진로선택 A/B/C는 1/2/3등급 대응, 지역전형 점수표 40/35/30.",
        "p.42: 출결=20점-(결석 1일당 1점)-(지각·조퇴·결과 3회당 1점), 0점 미만 0점.",
    ]
    return result_cls("ready", "계명대학교", row.get("department", ""), row.get("admission_track", ""), record, record_full, practical, total, avg_grade, regular + career, "KEIMYUNG_2027_OFFICIAL_RECORD_ATTENDANCE_CAREER", evidence, warnings)
