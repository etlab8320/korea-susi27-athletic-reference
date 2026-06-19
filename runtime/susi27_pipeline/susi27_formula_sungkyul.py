#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""성결대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "성결대학교"
FORMULA_KEY = "SUNGKYUL_2027_OFFICIAL_PE_RECORD400_PRACTICAL600"
PDF_PATH = "source_files/pdfs_official/성결대학교/2027_성결대학교_수시모집요강.pdf"
PDF_SHA256 = "65f26c125865bfdbbc08a18aec0e534941aadbf9c82ca1471c9f645b58f38ad0"
REFLECTED_GROUPS = {"국어", "수학", "영어", "사회", "과학", "한국사"}
GRADE_CONVERSION = {1: 5.0, 2: 4.5, 3: 4.0, 4: 3.5, 5: 3.0, 6: 2.5, 7: 2.0, 8: 1.5, 9: 1.0}
CAREER_TO_GRADE = {"A": 1, "B": 3, "C": 5}
PRACTICAL_EVENTS = ("제자리 멀리뛰기", "왕복 달리기 10M×4회", "윗몸 일으키기", "윗몸 앞으로 굽히기")
SCHOOL_VIOLENCE_DEDUCTION = {1: 0.0, 2: 0.0, 3: 0.0, 4: 3.0, 5: 3.0, 6: 5.0, 7: 5.0, 8: 20.0}

SCORE_400_TABLE: List[Tuple[float, float, float]] = [
    (4.91, 5.00, 400.0), (4.81, 4.90, 399.0), (4.71, 4.80, 398.0),
    (4.61, 4.70, 397.0), (4.51, 4.60, 396.0), (4.41, 4.50, 395.0),
    (4.31, 4.40, 394.0), (4.21, 4.30, 393.0), (4.11, 4.20, 392.0),
    (4.01, 4.10, 391.0), (3.91, 4.00, 390.0), (3.81, 3.90, 389.0),
    (3.71, 3.80, 388.0), (3.61, 3.70, 387.0), (3.51, 3.60, 386.0),
    (3.41, 3.50, 385.0), (3.31, 3.40, 384.0), (3.21, 3.30, 383.0),
    (3.11, 3.20, 382.0), (3.01, 3.10, 381.0), (2.91, 3.00, 380.0),
    (2.81, 2.90, 379.0), (2.71, 2.80, 378.0), (2.61, 2.70, 377.0),
    (2.51, 2.60, 376.0), (2.41, 2.50, 375.0), (2.31, 2.40, 374.0),
    (2.21, 2.30, 373.0), (2.11, 2.20, 372.0), (2.01, 2.10, 371.0),
    (1.91, 2.00, 370.0), (1.81, 1.90, 336.0), (1.71, 1.80, 302.0),
    (1.61, 1.70, 268.0), (1.51, 1.60, 234.0), (1.41, 1.50, 200.0),
    (1.31, 1.40, 160.0), (1.21, 1.30, 120.0), (1.11, 1.20, 80.0),
    (1.01, 1.10, 40.0), (1.00, 1.00, 0.0),
]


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


def _within_period(subject: Any) -> bool:
    grade = _to_int(getattr(subject, "grade", 0))
    semester = _to_int(getattr(subject, "semester", 0))
    return (grade, semester) <= (3, 1)


def _group(subject: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(subject, "category", "") or "")
    normalized = normalize_category(raw)
    if normalized in REFLECTED_GROUPS:
        return normalized
    subject_name = str(getattr(subject, "subject", "") or "")
    if "도덕" in raw or "역사" in raw or "도덕" in subject_name or "역사" in subject_name:
        return "사회"
    return normalized


def _summary(subject: Any, converted_grade: int, point: float, source: str, index: int) -> Dict[str, Any]:
    return {
        "index": index,
        "grade": _to_int(getattr(subject, "grade", 0)),
        "semester": _to_int(getattr(subject, "semester", 0)),
        "category": str(getattr(subject, "category", "") or ""),
        "subject": str(getattr(subject, "subject", "") or ""),
        "credit": _to_float(getattr(subject, "credit", 1.0), 1.0),
        "converted_grade": converted_grade,
        "point": point,
        "source": source,
    }


def _subject_rows(transcript: List[Any], normalize_category: Callable[[str], str]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_period(subject):
            continue
        group = _group(subject, normalize_category)
        if group not in REFLECTED_GROUPS and "진로" not in str(getattr(subject, "category", "") or ""):
            continue
        achievement = str(getattr(subject, "achievement", "") or "").strip().upper()
        rank_grade = getattr(subject, "rank_grade", None)
        if rank_grade not in (None, ""):
            grade = _to_int(rank_grade, -1)
            if 1 <= grade <= 9:
                regular.append(_summary(subject, grade, GRADE_CONVERSION[grade], "rank_grade", index))
        elif achievement in CAREER_TO_GRADE:
            grade = CAREER_TO_GRADE[achievement]
            career.append(_summary(subject, grade, GRADE_CONVERSION[grade], f"career_{achievement}", index))
    return regular, career


def _record_score(transcript: List[Any], normalize_category: Callable[[str], str]) -> Tuple[float, float | None, List[Dict[str, Any]], List[str]]:
    regular, career = _subject_rows(transcript, normalize_category)
    regular_selected = sorted(regular, key=lambda row: (-row["point"], -row["credit"], row["index"]))
    career_selected = sorted(career, key=lambda row: (-row["point"], -row["credit"], row["index"]))[:2]
    selected = (career_selected + regular_selected)[:12]
    warnings: List[str] = []
    if not selected:
        selected = [{"category": "부족과목", "subject": "반영과목 없음", "credit": 1.0, "converted_grade": 9, "point": 1.0, "source": "official_missing_subject_grade9"}]
        warnings.append("반영교과목 없음: 공식요강 기준 기본점수 이수단위 1, 석차등급 9 적용")
    credit_sum = sum(_to_float(row["credit"], 1.0) for row in selected)
    average = _round(sum(row["point"] * _to_float(row["credit"], 1.0) for row in selected) / credit_sum, "0.01")
    score = _record_from_average(average)
    selected.append({"category": "학생부교과", "subject": f"환산평균 {average:.2f} 공식 400점 표 적용", "point": score, "source": "official_400_table"})
    return score, average, selected, warnings


def _record_from_average(average: float) -> float:
    rounded = _round(average, "0.01")
    for low, high, score in SCORE_400_TABLE:
        if low <= rounded <= high:
            return score
    if rounded > 5.0:
        return 400.0
    return 0.0


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(600.0, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        total = 0.0
        for event in PRACTICAL_EVENTS:
            compact = event.replace(" ", "")
            total += min(150.0, max(0.0, _to_float(scores.get(event, scores.get(compact, 150.0)))))
        return _round(min(600.0, total), "0.01")
    if isinstance(scores, list):
        return _round(min(600.0, sum(min(150.0, max(0.0, _to_float(score))) for score in scores)), "0.01")
    return 600.0


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, bool, List[int]]:
    values = attendance.get("school_violence_measures")
    if values in (None, ""):
        values = attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0))
    if not isinstance(values, list):
        values = [values]
    measures = [_to_int(value) for value in values if _to_int(value) > 0]
    if 9 in measures:
        return 0.0, True, measures
    return sum(SCHOOL_VIOLENCE_DEDUCTION.get(measure, 0.0) for measure in measures), False, measures


def _evidence() -> List[str]:
    return [
        f"성결대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "p.40: 실기우수자 체육교육과 학생부교과 40% + 실기 60%, 체육교육과 모집인원 14",
        "p.49-p.50: 농어촌학생 체육교육과 학생부교과 40% + 실기 60%, 체육교육과 모집인원 4",
        "p.50-p.51: 국어/수학/영어/사회/과학/한국사 상위 12과목, 진로선택 2과목 포함, A/B/C=1/3/5등급",
        "p.51: 환산평균별 400점 학생부교과 점수표",
        "p.40-p.43: 체육교육과 실기 4종목 각 150점, 총 600점, 종목 결시 불합격",
        "p.61-p.62: 학교폭력 4-5호 3점, 6-7호 5점, 8호 20점, 9호 부적격",
    ]


def calc_sungkyul_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    record, average, selected, warnings = _record_score(transcript, normalize_category)
    practical = _practical_score(attendance)
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls("sungkyul_practical_absent_ineligible", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, 400.0, 600.0, None, average, selected, FORMULA_KEY, _evidence(), ["실기고사 한 종목이라도 결시하면 불합격"])
    deduction, ineligible, measures = _school_violence(attendance)
    if ineligible:
        selected.append({"category": "학교폭력", "subject": f"조치사항 {measures}", "point": None, "source": "official_ineligible_measure_9"})
        return result_cls("sungkyul_school_violence_ineligible", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record, 400.0, 600.0, None, average, selected, FORMULA_KEY, _evidence(), ["학교폭력 9호 조치사항은 부적격"])
    if deduction:
        selected.append({"category": "학교폭력", "subject": f"조치사항 {measures} 총점 감점", "point": -deduction, "source": "official_school_violence"})
    total = _round(record + practical - deduction, "0.01")
    return result_cls("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record, 400.0, 600.0, total, average, selected, FORMULA_KEY, _evidence(), warnings)
