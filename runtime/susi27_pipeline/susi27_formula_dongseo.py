#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""동서대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional, Tuple


PDF_PATH = "source_files/pdfs_official/동서대학교/2027_동서대학교_수시모집요강.pdf"
FORMULA_KEY = "DONGSEO_2027_OFFICIAL_TOP10_RECORD"
NON_CALC_KEY = "DONGSEO_2027_NON_CALCULATION_TRACK"
NOT_IN_KEY = "DONGSEO_2027_NOT_IN_OFFICIAL_GUIDE"
CORE_GROUPS = {"국어", "영어", "수학", "사회", "과학"}
CAREER_GRADE = {"A": 1, "B": 3, "C": 5}


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value or "{}")
    return {}


def _formula_key(row: Dict[str, Any], fallback: str) -> str:
    score_logic = _json_field(row, "score_logic_json")
    return str(score_logic.get("formula_key") or fallback)


def _before_3_1(item: Any) -> bool:
    return (int(item.grade), int(item.semester)) <= (3, 1)


def _point(converted_grade: int, record_full: float) -> float:
    per_subject_full = record_full / 10.0
    return per_subject_full - (int(converted_grade) - 1)


def _make_candidate(item: Any, group: str, converted: int, record_full: float, source: str) -> Dict[str, Any]:
    return {
        "grade": item.grade,
        "semester": item.semester,
        "category": group,
        "subject": item.subject,
        "credit": float(getattr(item, "credit", 1) or 1),
        "converted_grade": int(converted),
        "point": _point(int(converted), record_full),
        "source": source,
        "_identity": id(item),
    }


def _missing_candidate(index: int, record_full: float) -> Dict[str, Any]:
    return {
        "category": "부족과목",
        "subject": f"부족과목 {index}",
        "credit": 1.0,
        "converted_grade": 9,
        "point": _point(9, record_full),
        "source": "missing_subject_grade9",
    }


def _candidates(
    transcript: List[Any],
    record_full: float,
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for item in transcript:
        if not _before_3_1(item):
            continue
        group = normalize_category(str(getattr(item, "category", "") or ""))
        if group == "한국사":
            group = "사회"
        rank_grade = getattr(item, "rank_grade", None)
        if rank_grade is not None:
            regular.append(_make_candidate(item, group, int(rank_grade), record_full, "rank_grade"))
            continue
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if achievement in CAREER_GRADE:
            career.append(_make_candidate(item, group, CAREER_GRADE[achievement], record_full, f"career_{achievement}"))
    return regular, career


def _select_top10(
    transcript: List[Any],
    record_full: float,
    career_limit: int,
    normalize_category: Callable[[str], str],
) -> List[Dict[str, Any]]:
    regular, career = _candidates(transcript, record_full, normalize_category)
    core = [item for item in regular if item["category"] in CORE_GROUPS]
    core_selected = sorted(core, key=lambda x: (-float(x["point"]), -float(x["credit"]), x["subject"]))[:3]
    used = {item["_identity"] for item in core_selected}
    remaining_regular = [item for item in regular if item["_identity"] not in used]
    career_selected = sorted(career, key=lambda x: (-float(x["point"]), -float(x["credit"]), x["subject"]))[:career_limit]
    all_pool = remaining_regular + career_selected
    all_selected = sorted(all_pool, key=lambda x: (-float(x["point"]), -float(x["credit"]), x["subject"]))[:7]
    selected = core_selected + all_selected
    while len(selected) < 10:
        selected.append(_missing_candidate(len(selected) + 1, record_full))
    for item in selected:
        item.pop("_identity", None)
    return selected[:10]


def _attendance_days(attendance: Dict[str, Any]) -> int:
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0)
    late = float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)) or 0)
    early = float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)) or 0)
    result = float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)) or 0)
    return int(absent + ((late + early + result) // 3))


def _blocked_attendance(row: Dict[str, Any], result_cls: Any, days: int) -> Any:
    return result_cls(
        "dongseo_attendance_detail_unavailable",
        "동서대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        [],
        "DONGSEO_2027_ATTENDANCE_DETAIL_HELD",
        ["동서대학교 2027 수시모집요강 p.15: 고교생활우수자 출결점수 최고 100점/최저 90점만 확인됨"],
        [f"미인정 결석환산 {days}일에 대한 세부 감점표가 원문에 없어 추정 계산 금지"],
    )


def _non_calc(row: Dict[str, Any], result_cls: Any, formula_key: str, warning: str) -> Any:
    return result_cls(
        "non_calculation_track",
        "동서대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        [],
        formula_key,
        [f"공식 최종 수시모집요강 확보본 확인: {PDF_PATH}"],
        [warning],
    )


def _track_full_scores(row: Dict[str, Any]) -> Tuple[float, float, float, int, str]:
    track = row.get("admission_track", "")
    if track == "고교생활우수자":
        return 900.0, 100.0, 0.0, 4, "DONGSEO_2027_HIGHSCHOOL_LIFE_RECORD900_ATTENDANCE100"
    if track == "학생부면접":
        return 700.0, 0.0, 300.0, 2, "DONGSEO_2027_INTERVIEW_RECORD700_INTERVIEW300"
    if track == "실기":
        return 200.0, 0.0, 800.0, 2, "DONGSEO_2027_PRACTICAL_RECORD200_PRACTICAL800"
    return 1000.0, 0.0, 0.0, 2, "DONGSEO_2027_GENERAL_RECORD1000"


def calc_dongseo_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    non_calculation_result: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    if row.get("source_status") == "not_in_2027_official_guide":
        evidence = [
            "동서대학교 2027 수시모집요강 모집단위별 모집인원표 p.10: 운동처방학과 47명은 일반계교과4/학생부면접5/학생부종합5/실기33만 모집",
            "동서대학교 2027 수시모집요강 모집단위별 모집인원표 p.10: 체육학과 44명은 일반계교과3/학생부면접3/학생부종합5/실기33만 모집",
        ]
        return non_calculation_result(row, "동서대학교", _formula_key(row, NOT_IN_KEY), evidence, "공식 2027 수시모집요강 모집표에 해당 모집단위/전형 조합 없음")

    score = _json_field(row, "score_logic_json")
    if row.get("q_status") == "non_calculation_track" or score.get("calculation_scope") == "non_calculation_track":
        return _non_calc(row, result_cls, _formula_key(row, NON_CALC_KEY), "학생부종합/서류형 전형은 정성평가라 교과점수 자동 산출 대상 아님")

    record_full, attendance_full, other_full, career_limit, fallback_key = _track_full_scores(row)
    formula_key = _formula_key(row, fallback_key)
    days = _attendance_days(attendance)
    if attendance_full and days > 0:
        return _blocked_attendance(row, result_cls, days)

    selected = _select_top10(transcript, record_full, career_limit, normalize_category)
    course = sum(float(item["point"]) for item in selected)
    attendance_score = attendance_full
    other_score = float(attendance.get("interview_score", other_full) if other_full and "면접" in row.get("admission_track", "") else other_full)
    if row.get("admission_track") == "실기":
        other_score = float(attendance.get("practical_score", other_full))

    if attendance_full:
        selected.append({"category": "출결", "subject": f"미인정 결석환산 {days}일", "point": attendance_score})
    if other_full:
        selected.append({"category": "비교과/실기", "subject": row.get("admission_track", ""), "point": other_score})

    record = round(course + attendance_score, 6)
    total = round(record + other_score, 6)
    avg_grade = round(sum(float(item["converted_grade"]) for item in selected[:10]) / 10.0, 6)
    evidence = [
        "동서대학교 2027 수시모집요강 p.12: 일반계교과 학생부100, 고교생활우수자 학생부90+출결10, 학생부면접 학생부70+면접30, 실기 학생부20+실기80",
        "p.15: 고교생활우수자 학생부교과 900점+출결점수 100점=1,000점",
        "p.29~31: 운동처방학과/체육학과 실기 종목은 메디신볼 던지기, Z자 달리기, 제자리멀리뛰기이며 환산총점 800점",
        "p.32: 총 10과목 반영, 반영점수는 10과목 환산점수 합, 진로선택 A=1/B=3/C=5",
    ]
    warnings = []
    if any(item["source"] == "missing_subject_grade9" for item in selected[:10]):
        warnings.append("반영과목 부족분은 원문 p.32에 따라 9등급 기본점수로 채움")
    return result_cls(
        "ready",
        "동서대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        record,
        record_full + attendance_full,
        other_full,
        total,
        avg_grade,
        selected,
        formula_key,
        evidence,
        warnings,
    )
