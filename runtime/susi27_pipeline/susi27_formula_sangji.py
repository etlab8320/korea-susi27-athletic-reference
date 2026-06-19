#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""상지대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Callable, Dict, List, Tuple


FORMULA_KEY = "SANGJI_2027_PRACTICAL_COURSE300_ATTENDANCE_TOTAL_DEDUCTION_PRACTICAL700"
NON_CALC_KEY = "SANGJI_2027_NON_CALCULATION_TRACK"
ALLOWED_GROUPS = {"국어", "영어", "수학", "사회", "과학", "한국사"}
CAREER_GRADES = {"A": 1, "B": 3, "C": 6}
VIOLENCE_POINTS = {1: 0.0, 2: 5.0, 3: 5.0, 4: 10.0, 5: 15.0, 6: 20.0, 7: 25.0, 8: 30.0}


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value or "{}")
    return {}


def _semester_lte(item: Any) -> bool:
    return (int(item.grade), int(item.semester)) <= (3, 1)


def _attendance_days(attendance: Dict[str, Any]) -> int:
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0)
    late = float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)) or 0)
    leave = float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)) or 0)
    result = float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)) or 0)
    return int(absent + ((late + leave + result) // 3))


def _attendance_penalty(days: int) -> float:
    if days <= 3:
        return 0.0
    if days <= 6:
        return 5.0
    if days <= 10:
        return 10.0
    if days <= 19:
        return 15.0
    return 25.0


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> Tuple[List[Dict[str, Any]], float, List[str]]:
    by_semester: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
    career: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for item in transcript:
        if not _semester_lte(item):
            continue
        group = normalize_category(item.category)
        if group not in ALLOWED_GROUPS:
            continue
        if item.rank_grade is not None:
            by_semester.setdefault((int(item.grade), int(item.semester)), []).append({
                "grade": item.grade,
                "semester": item.semester,
                "category": group,
                "subject": item.subject,
                "credit": float(item.credit or 1),
                "converted_grade": int(item.rank_grade),
            })
            continue
        achievement = str(item.achievement or "").strip().upper()
        if achievement in CAREER_GRADES:
            career.append({
                "grade": item.grade,
                "semester": item.semester,
                "category": group,
                "subject": item.subject,
                "credit": float(item.credit or 1),
                "achievement": achievement,
                "converted_grade": CAREER_GRADES[achievement],
            })

    selected: List[Dict[str, Any]] = []
    for semester, values in sorted(by_semester.items()):
        values.sort(key=lambda x: (x["converted_grade"], -x["credit"]))
        used_groups = set()
        for item in values:
            group_key = "사회" if item["category"] == "한국사" else item["category"]
            if group_key in used_groups:
                continue
            selected.append(item)
            used_groups.add(group_key)
            if len(used_groups) == 2:
                break

    career.sort(key=lambda x: (x["converted_grade"], -x["credit"]))
    selected.extend(career[:3])
    while len(selected) < 10:
        selected.append({"category": "부족과목", "subject": f"최저등급 보정 {len(selected) + 1}", "credit": 1.0, "converted_grade": 9, "source": "최저 과목 수 미달 시 9등급 1단위"})
    credit_sum = sum(float(x["credit"]) for x in selected)
    if credit_sum <= 0:
        return selected, 9.0, ["반영 가능 과목 없음"]
    avg = sum(float(x["converted_grade"]) * float(x["credit"]) for x in selected) / credit_sum
    return selected, _round2(avg), warnings


def _practical_score(row: Dict[str, Any], attendance: Dict[str, Any]) -> float:
    full = float((_json_field(row, "practical_events_json")).get("practical_full_score") or 700)
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return _round2(min(full, max(0.0, float(attendance["practical_score"]))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        values = [float(v or 0) for v in scores.values()]
    elif isinstance(scores, list):
        values = [float(v or 0) for v in scores]
    else:
        return full
    if not values:
        return full
    return _round2(min(full, max(0.0, sum(values[:3]) / min(3, len(values)))))


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, bool, List[int]]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    if not measures:
        return 0.0, False, []
    highest = max(measures)
    if highest >= 9:
        return 0.0, True, [highest]
    return VIOLENCE_POINTS.get(highest, 0.0), False, [highest]


def calc_sangji_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    score_logic = _json_field(row, "score_logic_json")
    if score_logic.get("calculation_scope") == "non_calculation_track":
        return result_cls(
            "non_calculation_track",
            "상지대학교",
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            None,
            None,
            None,
            None,
            [],
            NON_CALC_KEY,
            ["상지대학교 2027 수시모집요강 p.26/p.39: 학생부종합 일반학과 및 농어촌 일반학과는 학생부 서류평가(정성) 100%"],
            ["non_calculation_track"],
        )

    selected, avg_grade, warnings = _select_subjects(transcript, normalize_category)
    converted = 0.0 if avg_grade >= 9.0 else _round2(avg_grade * -5 + 105)
    course = _round2(converted * 3.0)
    practical = _practical_score(row, attendance)
    days = _attendance_days(attendance)
    attendance_penalty = _attendance_penalty(days)
    violence_penalty, violence_ineligible, violence_measures = _school_violence(attendance)
    selected.append({"category": "출결감점", "subject": f"미인정 결석환산 {days}회", "point": -attendance_penalty})
    if violence_ineligible:
        selected.append({"category": "학교폭력", "subject": f"조치사항 {violence_measures[0]}호", "point": None, "source": "official_ineligible"})
        return result_cls(
            "sangji_school_violence_ineligible",
            "상지대학교",
            row.get("department", ""),
            row.get("admission_track", ""),
            course,
            300.0,
            700.0,
            None,
            avg_grade,
            selected,
            FORMULA_KEY,
            _evidence(),
            ["학교폭력 9호 조치사항은 부적격 처리"],
        )
    if violence_penalty:
        selected.append({"category": "학교폭력", "subject": f"조치사항 {violence_measures[0]}호 전형총점 감점", "point": -violence_penalty})
    total = _round2(course + practical - attendance_penalty - violence_penalty)
    evidence = _evidence()
    return result_cls("ready", "상지대학교", row.get("department", ""), row.get("admission_track", ""), course, 300.0, practical, total, avg_grade, selected, FORMULA_KEY, evidence, warnings)


def _evidence() -> List[str]:
    return [
        "상지대학교 2027 수시모집요강 공식 재확보본 SHA256 057be4622bf61da8f53b26e2afc0a050e5826ad54cbdf5e574f2cd74f66b7241",
        "lines 5810-5845: 실기일반 교과 30%, 출결 감점",
        "lines 5890-5895: 국어/영어/수학/사회(한국사 포함)/과학 중 학기별 최대 2과목, 교과 중복 불가, 동일비율",
        "lines 6410-6486: 실기일반 교과성적 총점 = 환산점수 x 3.0, 평균 9.00등급은 0점",
        "lines 6495-6532: 학생부교과 및 실기/실적 전형은 미인정 결석 횟수에 따라 총점에서 감점",
        "lines 8633-8636: 체육학전공 실기 종목 윗몸 일으키기, 제자리 멀리뛰기, 10M 왕복달리기",
        "lines 8823-8824: 종목별 취득점수의 평균값을 실기고사 점수로 반영",
    ]
