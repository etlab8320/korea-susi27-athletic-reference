#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""신라대학교 2027 수시 체육학부 정량 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "신라대학교"
PRACTICAL_KEY = "SILLA_2027_PRACTICAL_RECORD250_PRACTICAL750"
INTERVIEW_KEY = "SILLA_2027_INTERVIEW_RECORD600_INTERVIEW400"
RECORD1000_KEY = "SILLA_2027_RECORD1000"
PDF_PATH = "source_files/pdfs_official/신라대학교/2027_신라대학교_수시모집요강.pdf"
PDF_SHA256 = "38bafe4dba90b6106d3102e2a178803d7fa4630b8c766e1098fa2d33e7206cb7"
COMMON_GROUPS = {"국어", "수학", "영어", "한국사", "사회", "과학"}
CAREER_GRADES = {"A": 1.0, "B": 3.0, "C": 5.0}

RECORD100_POINTS = {1: 100.0, 2: 98.0, 3: 96.0, 4: 94.0, 5: 92.0, 6: 90.0, 7: 88.0, 8: 86.0, 9: 84.0}
PRACTICAL_RECORD_POINTS = {1: 25.0, 2: 24.0, 3: 23.0, 4: 22.0, 5: 21.0, 6: 20.0, 7: 19.0, 8: 17.0, 9: 15.0}
INTERVIEW_RECORD_POINTS = {1: 150.0, 2: 142.5, 3: 135.0, 4: 125.0, 5: 115.0, 6: 105.0, 7: 95.0, 8: 85.0, 9: 75.0}
RECORD100_TRACKS = {"일반고교과", "농어촌전형", "사회배려", "특성화고교과"}


def calc_silla_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    track = row.get("admission_track", "")
    if track == "실기우수자":
        selected = _select_top10(transcript, normalize_category)
        record_score = _sum_points(selected, PRACTICAL_RECORD_POINTS)
        practical_score = _practical_score(attendance)
        return _result(row, selected, record_score, 250.0, practical_score, record_score + practical_score, PRACTICAL_KEY, result_cls, attendance)
    if track == "면접우수자":
        selected = _select_interview4(transcript, normalize_category)
        record_score = _sum_points(selected, INTERVIEW_RECORD_POINTS)
        interview_score = _bounded_component(attendance.get("interview_score"), 400.0)
        return _result(row, selected, record_score, 600.0, interview_score, record_score + interview_score, INTERVIEW_KEY, result_cls, attendance)
    if track in RECORD100_TRACKS:
        selected = _select_top10(transcript, normalize_category)
        record_score = _sum_points(selected, RECORD100_POINTS)
        return _result(row, selected, record_score, 1000.0, 0.0, record_score, RECORD1000_KEY, result_cls, attendance)
    return result_cls("missing_plugin", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], RECORD1000_KEY, _evidence(), ["신라대 체육학부 공식 정량 산식 대상 외 전형"])


def _result(
    row: Dict[str, Any],
    selected: List[Dict[str, Any]],
    record_score: float,
    record_full: float,
    other_score: float,
    total: float,
    formula_key: str,
    result_cls: Any,
    attendance: Dict[str, Any],
) -> Any:
    reflected = list(selected)
    if other_score:
        label = "실기고사" if formula_key == PRACTICAL_KEY else "면접고사"
        reflected.append({"category": label[:2], "subject": label, "point": _round2(other_score)})
    violence_deduction = _school_violence_deduction(attendance, 1000.0)
    if violence_deduction:
        reflected.append({"category": "학교폭력", "subject": "학교폭력 감점", "point": -violence_deduction})
    adjusted_total = max(0.0, total - violence_deduction)
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        _round2(record_score),
        record_full,
        _round2(other_score),
        _round2(adjusted_total),
        _round2(sum(item["converted_grade"] for item in selected) / len(selected)),
        reflected,
        formula_key,
        _evidence(),
        [],
    )


def _select_top10(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        rank_grade = _rank_grade(item)
        if group in COMMON_GROUPS and rank_grade is not None:
            regular.append(_subject_row(item, group, rank_grade))
            continue
        career_grade = _career_grade(item)
        if career_grade is not None:
            career.append(_subject_row(item, group, career_grade))
    regular.sort(key=_subject_sort_key)
    career.sort(key=_subject_sort_key)
    selected = (regular + career[:3])[:10]
    while len(selected) < 10:
        selected.append({"grade": 0, "semester": 0, "category": "부족과목", "subject": "9등급 대체", "credit": 1.0, "converted_grade": 9})
    return selected


def _select_interview4(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    career: List[Dict[str, Any]] = []
    regular: List[Dict[str, Any]] = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        career_grade = _career_grade(item)
        if career_grade is not None:
            career.append(_subject_row(item, group, career_grade))
            continue
        rank_grade = _rank_grade(item)
        if rank_grade is not None:
            regular.append(_subject_row(item, group, rank_grade))
    career.sort(key=_subject_sort_key)
    regular.sort(key=_subject_sort_key)
    selected = (career + regular)[:4]
    while len(selected) < 4:
        selected.append({"grade": 0, "semester": 0, "category": "부족과목", "subject": "9등급 대체", "credit": 1.0, "converted_grade": 9})
    return selected


def _sum_points(selected: List[Dict[str, Any]], table: Dict[int, float]) -> float:
    return _round2(sum(table[int(item["converted_grade"])] for item in selected))


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return _bounded_component(attendance.get("practical_score"), 750.0)
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        values = [_to_float(value) for value in scores.values()]
    elif isinstance(scores, list):
        values = [_to_float(value) for value in scores]
    else:
        return 750.0
    if values and max(values) <= 100.0:
        values = [_round2(value * 2.5) for value in values]
    return _round2(min(750.0, sum(sorted(values, reverse=True)[:3])))


def _school_violence_deduction(attendance: Dict[str, Any], full_score: float) -> float:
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
        rate = 0.05
    elif highest >= 6:
        rate = 0.03
    elif highest >= 4:
        rate = 0.01
    else:
        rate = 0.0
    return _round2(full_score * rate)


def _bounded_component(value: Any, full_score: float) -> float:
    if value in (None, ""):
        return full_score
    return _round2(min(full_score, max(0.0, _to_float(value))))


def _subject_row(item: Any, group: str, converted_grade: float) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 0), 0.0),
        "converted_grade": int(converted_grade),
    }


def _subject_sort_key(row: Dict[str, Any]) -> Tuple[int, float, int, int, str]:
    return (int(row["converted_grade"]), -float(row["credit"]), int(row["grade"]), int(row["semester"]), str(row["subject"]))


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    text = f"{getattr(item, 'category', '') or ''} {getattr(item, 'subject', '') or ''}"
    if "한국사" in text:
        return "한국사"
    if "역사" in text or "도덕" in text or "윤리" in text:
        return "사회"
    return normalize_category(str(getattr(item, "category", "") or ""))


def _rank_grade(item: Any) -> int | None:
    value = _to_float_or_none(getattr(item, "rank_grade", None))
    if value is None:
        return None
    grade = int(value)
    return grade if 1 <= grade <= 9 else None


def _career_grade(item: Any) -> float | None:
    achievement = str(getattr(item, "achievement", "") or "").strip().upper()
    return CAREER_GRADES.get(achievement)


def _include_semester(item: Any) -> bool:
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= (3, 1)


def _to_float_or_none(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _to_float(value: Any, default: float = 0.0) -> float:
    parsed = _to_float_or_none(value)
    return default if parsed is None else parsed


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "lines 2082-2115: 일반고교과 학생부교과 100%(1000점), 지원 가능 고교유형",
        "lines 2151-2193: 면접우수자 학생부교과 60%(600점)+면접 40%(400점)",
        "lines 3307-3347: 실기우수자 체육학부 23명, 교과 11.8%(250점)+실기 88.2%(750점)",
        "lines 3367-3442: Z달리기, 제자리멀리뛰기, 좌전굴, 메디신볼 던지기, 한 종목 결시 시 불합격",
        "lines 3816-3880: 농어촌학생 학생부교과 100%(1000점), 읍면 소재 특목고(체육고 포함) 불인정",
        "lines 4457-4511: 반영교과, 일반 전형 상위 10과목 및 면접우수자 진로선택 4과목",
        "lines 4514-4616: 공통/일반선택, 면접우수자, 실기우수자 등급별 환산점수",
        "lines 4640-4655: 진로선택 성취도 A=1등급, B=3등급, C=5등급",
        "lines 4969-5015: 학교폭력 조치사항은 전형총점에서 최고 조치 1개 감점 비율 적용",
    ]
