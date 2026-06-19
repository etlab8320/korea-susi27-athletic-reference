#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""남서울대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "남서울대학교"
FORMULA_KEY = "NAMSEOUL_2027_TOP12_REGULAR_TOP3_CAREER"
NON_CALC_KEY = "NAMSEOUL_2027_NON_CALCULATION_TRACK"
INELIGIBLE_KEY = "NAMSEOUL_2027_SCHOOL_VIOLENCE_INELIGIBLE"
ALLOWED_GROUPS = {"국어", "수학", "영어", "한국사", "사회", "과학"}
GRADE_POINTS = {1: 100.0, 2: 90.0, 3: 80.0, 4: 70.0, 5: 60.0, 6: 50.0, 7: 40.0, 8: 30.0, 9: 0.0}
ACHIEVEMENT_POINTS = {"A": 100.0, "B": 80.0, "C": 60.0}


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _semester_lte(item: Any) -> bool:
    return (int(item.grade), int(item.semester)) <= (3, 1)


def _record_full_score(row: Dict[str, Any]) -> float:
    track = row.get("admission_track", "")
    score = _json_field(row, "score_logic_json")
    stage = (score or {}).get("stage_weights") or {}
    if "record_full_score" in stage:
        return float(stage["record_full_score"])
    if "실기" in track or "지역인재" in track:
        return 300.0
    return 300.0


def _practical_full_score(row: Dict[str, Any]) -> float:
    practical = _json_field(row, "practical_events_json")
    return float((practical or {}).get("practical_full_score") or 0)


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    return int(_to_float(value, float(default)))


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value or "{}")
    return {}


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> Tuple[List[Dict[str, Any]], float]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []

    for item in transcript:
        if not _semester_lte(item):
            continue
        group = normalize_category(item.category)
        if group not in ALLOWED_GROUPS:
            continue
        if item.rank_grade is not None:
            grade = int(item.rank_grade)
            regular.append({
                "grade": item.grade,
                "semester": item.semester,
                "category": group,
                "subject": item.subject,
                "credit": item.credit,
                "converted_grade": grade,
                "point": GRADE_POINTS.get(grade, 0.0),
                "source": "석차등급 과목",
            })
            continue
        achievement = str(item.achievement or "").strip().upper()
        if achievement in ACHIEVEMENT_POINTS:
            career.append({
                "grade": item.grade,
                "semester": item.semester,
                "category": group,
                "subject": item.subject,
                "credit": item.credit,
                "achievement": achievement,
                "converted_grade": {"A": 1, "B": 3, "C": 5}[achievement],
                "point": ACHIEVEMENT_POINTS[achievement],
                "source": "진로선택 성취도 과목",
            })

    regular.sort(key=lambda x: x["point"], reverse=True)
    career.sort(key=lambda x: x["point"], reverse=True)
    selected = regular[:12] + career[:3]
    for idx in range(max(0, 12 - len(regular))):
        selected.append({"category": "부족과목", "subject": f"석차등급 부족 {idx + 1}", "point": 0.0, "source": "미이수 과목 최저점 처리"})
    for idx in range(max(0, 3 - len(career))):
        selected.append({"category": "부족과목", "subject": f"진로선택 부족 {idx + 1}", "point": 0.0, "source": "미이수 과목 최저점 처리"})
    average_point = sum(float(x["point"]) for x in selected) / 15
    reflected_grade = sum(float(x.get("converted_grade") or 9) for x in selected) / 15
    return selected, reflected_grade if average_point else 9.0


def _practical_score(attendance: Dict[str, Any], full_score: float) -> float:
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list) and scores:
        top_two = sorted((_to_float(score) for score in scores), reverse=True)[:2]
        while len(top_two) < 2:
            top_two.append(0.0)
        return _round2(max(0.0, min(full_score, (sum(top_two) / 2.0) * 7.0)))
    raw_score = attendance.get("practical_raw_score")
    if raw_score not in (None, ""):
        return _round2(max(0.0, min(full_score, _to_float(raw_score) * 7.0)))
    direct_score = attendance.get("practical_score")
    if direct_score not in (None, ""):
        return _round2(max(0.0, min(full_score, _to_float(direct_score))))
    return full_score


def _violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get("school_violence_measures", attendance.get("school_violence_measure", attendance.get("학교폭력조치", "")))
    if isinstance(raw, list):
        return [_to_int(value) for value in raw if _to_int(value) > 0]
    if isinstance(raw, str) and "," in raw:
        return [_to_int(value) for value in raw.split(",") if _to_int(value) > 0]
    measure = _to_int(raw)
    return [measure] if measure > 0 else []


def _violence_result(attendance: Dict[str, Any]) -> Tuple[float, bool]:
    deduction = 0.0
    ineligible = False
    for measure in _violence_measures(attendance):
        if 1 <= measure <= 3:
            deduction += 10.0
        elif 4 <= measure <= 5:
            deduction += 20.0
        elif 6 <= measure <= 7:
            deduction += 30.0
        elif measure >= 8:
            ineligible = True
    return deduction, ineligible


def calc_namseoul_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    score_logic = _json_field(row, "score_logic_json")
    status = row.get("q_status", "") or score_logic.get("calculation_scope")
    if status == "non_calculation_track":
        return result_cls(
            "non_calculation_track",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            None,
            None,
            None,
            None,
            [],
            NON_CALC_KEY,
            ["남서울대학교 2027 수시모집요강 p.33: 학생부종합 면접형은 서류/면접 정성평가, 교과성적 정량 반영 없음"],
            ["non_calculation_track"],
        )

    selected, avg_grade = _select_subjects(transcript, normalize_category)
    avg_point = sum(float(x["point"]) for x in selected) / 15
    record_full = _record_full_score(row)
    record = _round2(avg_point / 100 * record_full)
    practical_full = _practical_full_score(row)
    practical = _practical_score(attendance, practical_full)
    deduction, ineligible = _violence_result(attendance)
    evidence = [
        "남서울대학교 2027 수시모집요강 p.34~35: 실기위주 체능은 실기70%+학생부교과30%",
        "p.40: 체육 실기고사 20m왕복달리기, 제자리멀리뛰기, 메디신볼 던지기 중 성적 높은 2개 종목 반영",
        "p.43: 교과성적은 석차등급 상위 12과목 + 진로선택 상위 3과목, 5학기(3학년 1학기까지), 반영교과 국어/수학/영어/한국사/사회/과학",
        "p.44: 석차등급 1~9 점수 100/90/80/70/60/50/40/30/0, 진로선택 A/B/C 100/80/60, 미이수 최저점 처리",
        "p.45: 실기위주 체능 교과 계산식은 평균점수 x 3",
        "p.45: 체능 실기고사 성적은 700점 만점 환산(실기고사 성적 x 7)",
        "p.47: 학생부위주(교과), 실기위주 학교폭력 1~3호 -10, 4~5호 -20, 6~7호 -30, 8~9호 불합격",
    ]
    if ineligible:
        return result_cls(
            "namseoul_school_violence_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            None,
            None,
            None,
            None,
            selected,
            INELIGIBLE_KEY,
            evidence,
            ["학교폭력 8~9호는 불합격(지원불가) 기준"],
        )
    selected_summary = list(selected)
    selected_summary.append({"category": "실기", "subject": "상위 2개 종목 평균 x 7", "point": practical})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "조치사항 누적 총점 감점", "point": -deduction})
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record,
        record_full,
        practical_full,
        _round2(max(0.0, record + practical - deduction)),
        _round2(avg_grade),
        selected_summary,
        FORMULA_KEY,
        evidence,
        [],
    )
