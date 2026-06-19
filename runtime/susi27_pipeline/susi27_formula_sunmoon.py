#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""선문대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Callable, Dict, List


FORMULA_KEY = "SUNMOON_2027_PRACTICAL_RECORD200_PRACTICAL800"
RANK_POINTS = {1: 10.0, 2: 9.0, 3: 8.0, 4: 7.0, 5: 6.0, 6: 5.0, 7: 4.0, 8: 3.0, 9: 2.0}
ACHIEVEMENT_POINTS = {"A": 9.5, "B": 7.5, "C": 5.5, "D": 3.5, "E": 1.5}
RANK_GROUPS = {"국어", "영어", "수학", "사회", "과학", "한국사"}
SCHOOL_VIOLENCE_DEDUCTIONS = {1: 17.0, 2: 17.0, 3: 34.0, 4: 34.0, 5: 68.0, 6: 68.0, 7: 68.0, 8: 136.0, 9: 136.0}


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value or "{}")
    return {}


def _round(value: float, places: str) -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _before_3_1(item: Any) -> bool:
    return (int(item.grade), int(item.semester)) <= (3, 1)


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    group = normalize_category(str(getattr(item, "category", "") or ""))
    if group == "한국사":
        return "한국사"
    return group


def _rank_candidates(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    selected = []
    for item in transcript:
        if not _before_3_1(item) or getattr(item, "rank_grade", None) is None:
            continue
        group = _group(item, normalize_category)
        if group not in RANK_GROUPS:
            continue
        grade = int(item.rank_grade)
        selected.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "converted_grade": grade,
            "point": RANK_POINTS[grade],
            "source": "rank_grade",
        })
    return sorted(selected, key=lambda x: (-float(x["point"]), x["subject"]))[:12]


def _career_candidates(transcript: List[Any]) -> List[Dict[str, Any]]:
    selected = []
    for item in transcript:
        if not _before_3_1(item):
            continue
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if achievement not in ACHIEVEMENT_POINTS or getattr(item, "rank_grade", None) is not None:
            continue
        selected.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": "진로선택",
            "subject": item.subject,
            "achievement": achievement,
            "point": ACHIEVEMENT_POINTS[achievement],
            "source": f"career_{achievement}",
        })
    return sorted(selected, key=lambda x: (-float(x["point"]), x["subject"]))[:3]


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    rank = _rank_candidates(transcript, normalize_category)
    while len(rank) < 12:
        rank.append({
            "category": "부족과목",
            "subject": f"부족과목 {len(rank) + 1}",
            "converted_grade": 9,
            "point": 2.0,
            "source": "missing_subject_grade9",
        })
    career = _career_candidates(transcript)
    return rank + career


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = []
    for value in raw:
        if value in (None, ""):
            continue
        try:
            measures.append(int(float(value)))
        except (TypeError, ValueError):
            continue
    return max((SCHOOL_VIOLENCE_DEDUCTIONS.get(measure, 0.0) for measure in measures), default=0.0)


def calc_sunmoon_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    selected = _select_subjects(transcript, normalize_category)
    denominator = len(selected)
    average = _round(sum(float(item["point"]) for item in selected) / denominator, "0.001")
    record = _round(average * 20.0, "0.000001")
    practical = float(attendance.get("practical_score", (_json_field(row, "practical_events_json")).get("practical_full_score") or 800))
    violence_deduction = _school_violence_deduction(attendance)
    total = max(0.0, _round(record + practical - violence_deduction, "0.01"))
    selected.append({"category": "환산점수", "subject": "선택교과목 등급평균", "point": average})
    if violence_deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 최고 감점", "point": -violence_deduction})
    evidence = [
        "선문대학교 2027 수시모집요강 p.36: 실기/실적 일반전형 실기80% + 학생부교과20%, 학생부 200점 + 실기 800점",
        "p.15: 국어/영어/수학/사회/과학/한국사 석차등급 우수 12과목 + 진로선택 성취도 우수 3과목, 총 15과목 반영",
        "p.15: 석차등급 과목 12개 미만은 부족 과목 수만큼 9등급 2점 처리",
        "p.15~16: 석차등급 10/9/8/7/6/5/4/3/2, 진로선택 A/B/C/D/E=9.5/7.5/5.5/3.5/1.5",
        "p.16: 실기전형 교과 20% 기준 환산점수 x20 = 200점 만점",
        "p.16: 학교폭력 조치사항은 총점 1,000점 기준 1~2호 17점, 3~4호 34점, 5~7호 68점, 8~9호 136점 감점, 2건 이상은 최고 감점 1건 반영",
    ]
    warnings = []
    if any(item.get("source") == "missing_subject_grade9" for item in selected):
        warnings.append("석차등급 반영교과목 12개 미만: 부족 과목은 원문 기준 9등급 2점 처리")
    if not any(str(item.get("source", "")).startswith("career_") for item in selected):
        warnings.append("진로선택 성취도 과목 없음: 원문 p.15에 따라 석차등급 12과목 평균으로 산출")
    return result_cls(
        "ready",
        "선문대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        record,
        200.0,
        800.0,
        total,
        None,
        selected,
        FORMULA_KEY,
        evidence,
        warnings,
    )
