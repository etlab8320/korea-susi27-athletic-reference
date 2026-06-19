#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""동국대학교 서울/WISE 2027 수시 공식요강 산식."""
from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "동국대학교"
FORMULA_KEY = "DONGGUK_2027_OFFICIAL_SEOUL_WISE_ROW_SPLIT"
WISE_PDF = "source_files/pdfs_official/동국대학교_WISE/2027_동국대학교_WISE_수시모집요강.pdf"
SEOUL_PDF = "verify_27_audit/fetched_pdfs/동국대학교.pdf"
WISE_GRADE_POINTS = {1: 100.0, 2: 99.0, 3: 98.0, 4: 96.0, 5: 90.0, 6: 85.0, 7: 75.0, 8: 60.0, 9: 0.0}
SEOUL_GRADE_POINTS = {1: 200.0, 2: 199.4, 3: 198.6, 4: 198.0, 5: 196.0, 6: 174.0, 7: 140.0, 8: 120.0, 9: 100.0}


def _round(value: float, places: str = "0.000001") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _allowed_subject(subject: Any, allowed: set[str], normalize_category: Callable[[str], str]) -> bool:
    category = normalize_category(str(getattr(subject, "category", "") or ""))
    return category in allowed and getattr(subject, "rank_grade", None) is not None


def _select_rank_subjects(
    transcript: List[Any],
    allowed: set[str],
    limit: int,
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], bool]:
    rows: List[Dict[str, Any]] = []
    for subject in transcript:
        if (int(subject.grade), int(subject.semester)) > (3, 1):
            continue
        if not _allowed_subject(subject, allowed, normalize_category):
            continue
        grade = max(1, min(9, int(subject.rank_grade)))
        rows.append({
            "grade": subject.grade,
            "semester": subject.semester,
            "category": normalize_category(str(getattr(subject, "category", "") or "")),
            "subject": subject.subject,
            "credit": _to_float(getattr(subject, "credit", 1), 1),
            "converted_grade": grade,
        })
    rows.sort(key=lambda item: (item["converted_grade"], -item["credit"], item["subject"]))
    return rows[:limit], len(rows) >= limit


def _weighted_average_point(selected: List[Dict[str, Any]], point_table: Dict[int, float]) -> Tuple[float, float]:
    credit_sum = sum(item["credit"] for item in selected)
    if credit_sum <= 0:
        return 0.0, 0.0
    avg_point = sum(point_table[item["converted_grade"]] * item["credit"] for item in selected) / credit_sum
    avg_grade = sum(item["converted_grade"] * item["credit"] for item in selected) / credit_sum
    return _round(avg_point), _round(avg_grade)


def _simple_average_point(selected: List[Dict[str, Any]], point_table: Dict[int, float]) -> Tuple[float, float]:
    if not selected:
        return 0.0, 0.0
    avg_point = sum(point_table[item["converted_grade"]] for item in selected) / len(selected)
    avg_grade = sum(item["converted_grade"] for item in selected) / len(selected)
    return _round(avg_point), _round(avg_grade)


def _formula_key(row: Dict[str, Any]) -> str:
    try:
        logic = json.loads(row.get("score_logic_json") or "{}")
    except (TypeError, ValueError):
        logic = {}
    return str(logic.get("formula_key") or FORMULA_KEY)


def _attendance_days(attendance: Dict[str, Any]) -> int:
    absent = _to_float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)))
    late = _to_float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)))
    early = _to_float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)))
    result = _to_float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)))
    return int(absent + int((late + early + result) // 3))


def _seoul_attendance_score(days: int) -> float:
    if days <= 3:
        return 100.0
    if days <= 6:
        return 94.0
    if days <= 9:
        return 88.0
    if days <= 12:
        return 82.0
    if days <= 15:
        return 76.0
    if days <= 18:
        return 70.0
    if days <= 21:
        return 64.0
    if days <= 24:
        return 58.0
    return 50.0


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    return _to_float(attendance.get("school_violence_deduction", attendance.get("학교폭력감점", 0)))


def _seoul_practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return min(700.0, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        raw_total = sum(_to_float(score) for score in scores.values())
    elif isinstance(scores, list):
        raw_total = sum(_to_float(score) for score in scores)
    else:
        return 700.0
    if raw_total <= 400.0:
        return _round(raw_total / 400.0 * 700.0, "0.01")
    return min(700.0, max(0.0, raw_total))


def _result(
    row: Dict[str, Any],
    result_cls: Any,
    record_score: float,
    record_full: float,
    other_full: float,
    total: float,
    avg_grade: float,
    selected: List[Dict[str, Any]],
    evidence: List[str],
    warnings: List[str],
) -> Any:
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        _round(record_score),
        record_full,
        other_full,
        _round(total, "0.01"),
        avg_grade,
        selected,
        _formula_key(row),
        evidence,
        warnings,
    )


def _wise(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    selected, enough = _select_rank_subjects(transcript, {"국어", "영어"}, 6, normalize_category)
    if not enough:
        return result_cls("dongguk_wise_transcript_detail_unavailable", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, selected, FORMULA_KEY, [], ["WISE 예체능 공식 반영과목 6과목을 산출할 수 없음"])
    avg_point, avg_grade = _weighted_average_point(selected, WISE_GRADE_POINTS)
    track = str(row.get("admission_track", ""))
    is_practical = track == "실기"
    record_full = 300.0 if is_practical else 1000.0
    record_score = avg_point * (record_full / 100.0)
    practical_full = 700.0 if is_practical else 0.0
    practical_score = _to_float(attendance.get("practical_score"), practical_full)
    deduction = _school_violence_deduction(attendance)
    total = record_score + practical_score - deduction
    evidence = [
        f"동국대학교 WISE 2027 수시모집요강 공식 PDF: {WISE_PDF}",
        "lines 84-85: 정원 외 예체능은 2027 학생부(교과) 100%로 변경",
        "lines 1468-1490: 실기우수자 스포츠과학전공/스포츠의학전공 학생부교과 300점 + 실기 700점",
        "lines 1822-1864, 1877-1918, 1995-2034: 농어촌/특성화고교/기회균형Ⅱ 학생부교과 1,000점 및 예체능 국어·영어 6과목",
        "lines 2057-2103, 2273-2284, 2316-2339: 등급환산점수표, 상위 교과 선택 기준, 반영비율 적용",
    ]
    if deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})
    return _result(row, result_cls, record_score, record_full, practical_full, total, avg_grade, selected, evidence, [])


def _seoul_pe(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    selected, enough = _select_rank_subjects(transcript, {"국어", "수학", "사회", "과학", "영어", "한국사"}, 10, normalize_category)
    if not enough:
        return result_cls("dongguk_seoul_transcript_detail_unavailable", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, selected, FORMULA_KEY, [], ["서울 체육교육과 공식 반영과목 10과목을 산출할 수 없음"])
    avg_point, avg_grade = _simple_average_point(selected, SEOUL_GRADE_POINTS)
    days = _attendance_days(attendance)
    attendance_score = _seoul_attendance_score(days)
    practical_full = 700.0
    practical_score = _seoul_practical_score(attendance)
    deduction = _school_violence_deduction(attendance)
    record_score = avg_point + attendance_score
    total = record_score + practical_score - deduction
    selected.append({"category": "출결", "subject": f"미인정 환산 결석 {days}일", "point": attendance_score})
    if deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})
    evidence = [
        f"동국대학교 서울 2027 수시모집요강 공식 PDF: {SEOUL_PDF}",
        "lines 7837-7909: 체육교육과 실기 22명, 실기 700점 + 교과 200점 + 출결 100점",
        "lines 7914-8001: 국어·수학·사회·과학·영어·한국사 석차등급 상위 10과목, 교과/출결 점수표",
        "lines 8003-8044, 8134-8171: 실기 4종목 합산 400점 후 700점 만점 환산",
    ]
    return _result(row, result_cls, record_score, 300.0, practical_full, total, avg_grade, selected, evidence, [])


def calc_dongguk_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    if row.get("department") == "체육교육과":
        return _seoul_pe(row, transcript, attendance, result_cls, normalize_category)
    return _wise(row, transcript, attendance, result_cls, normalize_category)
