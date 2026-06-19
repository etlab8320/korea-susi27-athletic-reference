#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""경성대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "경성대학교"
FORMULA_KEY = "KYUNGSUNG_2027_OFFICIAL_SPORTS_HEALTH_RECORD100_PRACTICAL900"
NON_CALC_KEY = "KYUNGSUNG_2027_STUDENT_RECORD_COMPREHENSIVE_NON_CALCULATION"
PDF_PATH = "source_files/pdfs_official/경성대학교/2027_경성대학교_수시모집요강.pdf"
PDF_SHA256 = "b80045807df5f1e6b89b33d927f319bb3dfceb15dfe0d5740cd3c885aa87ec1c"
GRADE_POINTS = {1: 100.0, 2: 98.0, 3: 96.0, 4: 94.0, 5: 92.0, 6: 90.0, 7: 88.0, 8: 86.0, 9: 84.0}
CAREER_TO_GRADE = {"A": 2, "B": 4, "C": 6}
PRACTICAL_EVENTS = ("지그재그런", "제자리멀리뛰기")


def _round(value: float, places: str = "0.001") -> float:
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
    return (_to_int(getattr(subject, "grade", 0)), _to_int(getattr(subject, "semester", 0))) <= (3, 1)


def _bucket(subject: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(subject, "category", "") or "")
    name = str(getattr(subject, "subject", "") or "")
    normalized = normalize_category(raw)
    if normalized in {"국어", "수학", "영어"}:
        return normalized
    if normalized in {"사회", "과학", "한국사"} or "탐구" in raw or "한국사" in name:
        return "탐구"
    return "기타"


def _summary(subject: Any, bucket: str, grade: int, source: str, index: int) -> Dict[str, Any]:
    return {
        "index": index,
        "grade": _to_int(getattr(subject, "grade", 0)),
        "semester": _to_int(getattr(subject, "semester", 0)),
        "category": str(getattr(subject, "category", "") or ""),
        "bucket": bucket,
        "subject": str(getattr(subject, "subject", "") or ""),
        "credit": _to_float(getattr(subject, "credit", 1.0), 1.0),
        "converted_grade": grade,
        "point": GRADE_POINTS[grade],
        "source": source,
    }


def _record_score(transcript: List[Any], normalize_category: Callable[[str], str]) -> Tuple[float, float | None, List[Dict[str, Any]], List[str]]:
    rows_by_bucket: Dict[str, List[Dict[str, Any]]] = {key: [] for key in ("국어", "수학", "영어", "탐구", "기타")}
    career_rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_period(subject):
            continue
        bucket = _bucket(subject, normalize_category)
        rank_grade = getattr(subject, "rank_grade", None)
        achievement = str(getattr(subject, "achievement", "") or "").strip().upper()
        if rank_grade not in (None, ""):
            grade = _to_int(rank_grade, -1)
            if 1 <= grade <= 9:
                rows_by_bucket[bucket].append(_summary(subject, bucket, grade, "rank_grade", index))
        elif achievement in CAREER_TO_GRADE:
            career_rows.append(_summary(subject, "기타", CAREER_TO_GRADE[achievement], f"career_{achievement}", index))
    rows_by_bucket["기타"].extend(sorted(career_rows, key=lambda row: (row["converted_grade"], row["index"]))[:2])
    selected: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for bucket in ("국어", "수학", "영어", "탐구", "기타"):
        candidates = sorted(rows_by_bucket[bucket], key=lambda row: (row["converted_grade"], -row["credit"], row["index"]))
        selected.extend(candidates[:2])
        if len(candidates) < 2:
            warnings.append(f"{bucket} 반영과목 2과목 미만")
    if len(selected) < 10:
        return 0.0, None, selected, warnings + ["공식 반영과목 10과목 미만: 정량점수 확정 불가"]
    average = _round(sum(row["point"] for row in selected[:10]) / 10.0, "0.001")
    selected.append({"category": "학생부교과", "subject": f"5개 영역 각 2과목 평균 {average:.3f}", "point": average, "source": "official_record_formula"})
    return average, average, selected[:11], warnings


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(900.0, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        raw = sum(min(100.0, max(0.0, _to_float(scores.get(event, scores.get(event.replace(" ", ""), 100.0))))) for event in PRACTICAL_EVENTS)
        return _round(raw * 4.5, "0.001")
    if isinstance(scores, list):
        return _round(sum(min(100.0, max(0.0, _to_float(score))) for score in scores[:2]) * 4.5, "0.001")
    return 900.0


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, bool, int]:
    values = attendance.get("school_violence_measures")
    if values in (None, ""):
        values = attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0))
    if not isinstance(values, list):
        values = [values]
    measures = [_to_int(value) for value in values if _to_int(value) > 0]
    highest = max(measures) if measures else 0
    if highest >= 8:
        return 0.0, True, highest
    if highest >= 4:
        return 50.0, False, highest
    if highest >= 1:
        return 25.0, False, highest
    return 0.0, False, highest


def _evidence() -> List[str]:
    return [
        f"경성대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "p.48: 실기특별전형 스포츠건강학과 30명, 학생부교과 100점 + 실기 900점, 총점 1000점",
        "p.48: 스포츠건강학과 실기 최저점 0, 지원자격 미달/서류미제출/실기고사 결시자 불합격",
        "p.48-p.49: 5학기 반영, 국어/수학/영어/탐구/기타 각 2과목 총 10과목, 진로선택은 기타에서 최대 2과목 A=2/B=4/C=6등급",
        "p.52: 스포츠건강학과 실기 지그재그런 100점 + 제자리멀리뛰기 100점, 합계 900점(=200×4.5)",
        "p.59: 실기/실적전형 학교폭력 1~3호 25점 감점, 4~7호 50점 감점, 8~9호 부적격, 다수 조치사항은 최고 호수 적용",
    ]


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    return result_cls("non_calculation_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], NON_CALC_KEY, _evidence(), ["학생부종합전형은 학생부 종합평가 정성평가로 정량 교과점수 자동 산출 대상이 아님"])


def calc_kyungsung_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    track = str(row.get("admission_track", "") or "")
    if "종합" in track:
        return _non_calculation(row, result_cls)
    record, average, selected, warnings = _record_score(transcript, normalize_category)
    practical = _practical_score(attendance)
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls("kyungsung_practical_absent_ineligible", UNIVERSITY, row.get("department", ""), track, None, 100.0, 900.0, None, average, selected, FORMULA_KEY, _evidence(), ["실기고사 결시자는 불합격"])
    deduction, ineligible, measure = _school_violence(attendance)
    if ineligible:
        selected.append({"category": "학교폭력", "subject": f"{measure}호 조치사항", "point": None, "source": "official_ineligible"})
        return result_cls("kyungsung_school_violence_ineligible", UNIVERSITY, row.get("department", ""), track, record, 100.0, 900.0, None, average, selected, FORMULA_KEY, _evidence(), ["학교폭력 8호 또는 9호는 부적격"])
    if deduction:
        selected.append({"category": "학교폭력", "subject": f"{measure}호 조치사항 전형총점 감점", "point": -deduction, "source": "official_school_violence"})
    total = _round(record + practical - deduction, "0.001")
    return result_cls("ready", UNIVERSITY, row.get("department", ""), track, record, 100.0, 900.0, total, average, selected, FORMULA_KEY, _evidence(), warnings)
