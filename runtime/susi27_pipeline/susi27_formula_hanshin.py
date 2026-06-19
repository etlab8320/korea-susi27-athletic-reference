#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한신대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Callable, Dict, List, Tuple


FORMULA_KEY = "HANSHIN_2027_PE_RECORD450_PRACTICAL550"
GRADE_POINTS = {1: 100.0, 2: 99.0, 3: 98.0, 4: 97.0, 5: 96.0, 6: 95.0, 7: 94.0, 8: 80.0, 9: 50.0}
ALLOWED_GROUPS = {"국어", "수학", "영어", "사회", "과학"}
SCHOOL_VIOLENCE_DEDUCTIONS = {1: 0.0, 2: 0.0, 3: 0.0, 4: 3.0, 5: 3.0, 6: 5.0, 7: 5.0, 8: 20.0, 9: 20.0}


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value or "{}")
    return {}


def _round(value: float, places: str) -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _within_semester_limit(item: Any, include_grade3_semester2: bool = False) -> bool:
    limit = (3, 2) if include_grade3_semester2 else (3, 1)
    return (int(item.grade), int(item.semester)) <= limit


def _candidate(item: Any, normalize_category: Callable[[str], str], include_grade3_semester2: bool = False) -> Dict[str, Any] | None:
    if not _within_semester_limit(item, include_grade3_semester2) or getattr(item, "rank_grade", None) is None:
        return None
    group = normalize_category(str(getattr(item, "category", "") or ""))
    if group == "한국사":
        group = "사회"
    if group not in ALLOWED_GROUPS:
        return None
    grade = int(item.rank_grade)
    return {
        "grade": item.grade,
        "semester": item.semester,
        "category": group,
        "subject": item.subject,
        "credit": float(getattr(item, "credit", 1) or 1),
        "converted_grade": grade,
        "point": GRADE_POINTS[grade],
    }


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str], include_grade3_semester2: bool = False) -> List[Dict[str, Any]]:
    candidates = []
    for item in transcript:
        candidate = _candidate(item, normalize_category, include_grade3_semester2)
        if candidate is not None:
            candidates.append(candidate)
    return sorted(candidates, key=lambda x: (-float(x["point"]), -float(x["credit"]), x["subject"]))[:12]


def _average_score(selected: List[Dict[str, Any]]) -> Tuple[float, float]:
    credits = sum(float(item["credit"]) for item in selected)
    if credits <= 0:
        return 0.0, 9.0
    score = sum(float(item["point"]) * float(item["credit"]) for item in selected) / credits
    grade = sum(float(item["converted_grade"]) * float(item["credit"]) for item in selected) / credits
    return _round(score, "0.001"), _round(grade, "0.000001")


def _insufficient_subjects(row: Dict[str, Any], result_cls: Any, selected: List[Dict[str, Any]]) -> Any:
    return result_cls(
        "hanshin_insufficient_reflected_subjects",
        "한신대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        selected,
        "HANSHIN_2027_INSUFFICIENT_12_SUBJECTS",
        ["한신대학교 2027 수시모집요강 p.36: 학생부 성적 반영과목수가 12과목 미만이면 지원자격 미달 처리"],
        [f"반영 가능 과목 {len(selected)}개로 12과목 미만"],
    )


def calc_hanshin_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    include_grade3_semester2 = bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))
    selected = _select_subjects(transcript, normalize_category, include_grade3_semester2)
    if len(selected) < 12:
        return _insufficient_subjects(row, result_cls, selected)

    avg_score, avg_grade = _average_score(selected)
    record = _round(avg_score * 4.5, "0.000001")
    practical = float(attendance.get("practical_score", (_json_field(row, "practical_events_json")).get("practical_full_score") or 550))
    violence = _school_violence_deduction(attendance)
    total = _round(max(0.0, record + practical - violence), "0.01")
    selected.append({"category": "환산", "subject": "평균교과성적점수 100점 만점", "point": avg_score})
    if violence:
        selected.append({"category": "학교폭력", "subject": "최고 호수 기준 전형총점 감점", "point": -violence})
    evidence = [
        "한신대학교 2027 수시모집요강 p.30: 실기(체육실기)전형 학생부교과45% + 체육실기55%, 모집인원 22명",
        "p.36: 국어/수학/영어/사회/과학교과 중 12과목, 진로선택과목 미반영, 보통교과만 반영",
        "p.36: 2027년 2월 졸업예정자는 3학년 1학기까지, 고교졸업자는 전학년 성적 반영",
        "p.37: 석차등급 환산점수 1~9등급=100/99/98/97/96/95/94/80/50",
        "p.37: 평균교과성적점수는 이수단위 가중 평균 후 소수 넷째 자리 반올림 셋째 자리, 체육실기 학생부=교과성적점수×4.5",
        "p.37: 전형총점은 소수 셋째 자리 반올림 둘째 자리 반영",
        "p.37: 학교폭력 조치사항 감점은 1~3호 0점, 4~5호 3점, 6~7호 5점, 8~9호 20점이며 전형총점 1,000점에 반영",
    ]
    return result_cls(
        "ready",
        "한신대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        record,
        450.0,
        550.0,
        total,
        avg_grade,
        selected,
        FORMULA_KEY,
        evidence,
        [],
    )


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if raw in (None, ""):
        return 0.0
    values = raw if isinstance(raw, list) else [raw]
    measures = [int(float(value)) for value in values if value not in (None, "")]
    return max((SCHOOL_VIOLENCE_DEDUCTIONS.get(measure, 0.0) for measure in measures), default=0.0)
