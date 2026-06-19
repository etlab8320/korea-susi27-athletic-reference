#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""경기대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_DOWN
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "경기대학교"
SPORTS_SCIENCE_FORMULA_KEY = "KYONGGI_2027_OFFICIAL_SPORTS_SCIENCE_RECORD30_PRACTICAL70"
PE_DEPARTMENT_FORMULA_KEY = "KYONGGI_2027_OFFICIAL_PE_DEPT_RECORD40_PRACTICAL60"
PDF_PATH = "source_files/pdfs_official/경기대학교/2027_경기대학교_수시모집요강.pdf"
PDF_SHA256 = "3efd27b57fddd7f0e2b08100d47783f6bbd2167eb0a1be36a7c3f77cb4844f3e"
REFLECTED_GROUPS = {"국어", "수학", "영어", "사회", "과학", "한국사"}
GRADE_POINTS = {1: 100.0, 2: 99.0, 3: 97.0, 4: 95.0, 5: 90.0, 6: 85.0, 7: 60.0, 8: 20.0, 9: 0.0}
CAREER_POINTS = {"A": 100.0, "B": 99.0, "C": 95.0}
SCHOOL_VIOLENCE_DEDUCTION = {1: 0.1, 2: 0.2, 3: 0.3, 4: 5.0, 5: 10.0, 6: 20.0, 7: 30.0}


def _config(row: Dict[str, Any]) -> Dict[str, Any]:
    department = str(row.get("department", "") or "")
    if "체육학과" in department:
        return {
            "formula_key": PE_DEPARTMENT_FORMULA_KEY,
            "record_multiplier": 0.4,
            "record_full": 40.0,
            "practical_full": 60.0,
            "practical_events": ("20m왕복달리기", "제자리멀리뛰기"),
            "raw_event_full": 200.0,
            "raw_total_full": 400.0,
            "evidence": [
                "p.25: 체육학과 실기 60%(60점) + 학교생활기록부 교과 40%(40점), 합계 100점, 수능최저 미적용",
                "p.26: 체육학과 실기고사 20m왕복달리기, 제자리멀리뛰기 2종목, 종목별 200점 배점표",
            ],
        }
    return {
        "formula_key": SPORTS_SCIENCE_FORMULA_KEY,
        "record_multiplier": 0.3,
        "record_full": 30.0,
        "practical_full": 70.0,
        "practical_events": ("20m왕복달리기", "제자리멀리뛰기", "메디신볼던지기"),
        "raw_event_full": 100.0,
        "raw_total_full": 300.0,
        "evidence": [
            "p.25: 스포츠과학부 실기 70%(70점) + 학교생활기록부 교과 30%(30점), 합계 100점, 수능최저 미적용",
            "p.27: 스포츠과학부 실기고사 20m왕복달리기, 제자리멀리뛰기, 메디신볼던지기 각 100점 배점표",
        ],
    }


def _truncate(value: float, places: str = "0.001") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_DOWN))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    return int(_to_float(value, float(default)))


def _include_grade3_semester2(attendance: Dict[str, Any]) -> bool:
    return bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))


def _within_period(subject: Any, attendance: Dict[str, Any]) -> bool:
    grade = _to_int(getattr(subject, "grade", 0))
    semester = _to_int(getattr(subject, "semester", 0))
    if (grade, semester) <= (3, 1):
        return True
    return grade == 3 and semester == 2 and _include_grade3_semester2(attendance)


def _group(subject: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(subject, "category", "") or "")
    subject_name = str(getattr(subject, "subject", "") or "")
    normalized = normalize_category(raw)
    if normalized in REFLECTED_GROUPS:
        return normalized
    if "통합사회" in raw or "통합사회" in subject_name or "도덕" in subject_name or "역사" in subject_name:
        return "사회"
    if "통합과학" in raw or "통합과학" in subject_name:
        return "과학"
    return normalized


def _summary(subject: Any, point: float, source: str, index: int) -> Dict[str, Any]:
    return {
        "index": index,
        "grade": _to_int(getattr(subject, "grade", 0)),
        "semester": _to_int(getattr(subject, "semester", 0)),
        "category": str(getattr(subject, "category", "") or ""),
        "subject": str(getattr(subject, "subject", "") or ""),
        "credit": _to_float(getattr(subject, "credit", 1.0), 1.0),
        "point": point,
        "source": source,
    }


def _weighted_average(rows: List[Dict[str, Any]]) -> float | None:
    credit_sum = sum(_to_float(row.get("credit"), 1.0) for row in rows)
    if credit_sum <= 0:
        return None
    return sum(_to_float(row.get("point")) * _to_float(row.get("credit"), 1.0) for row in rows) / credit_sum


def _record_score(transcript: List[Any], attendance: Dict[str, Any], normalize_category: Callable[[str], str], config: Dict[str, Any]) -> Tuple[float, float | None, List[Dict[str, Any]], List[str]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_period(subject, attendance):
            continue
        group = _group(subject, normalize_category)
        achievement = str(getattr(subject, "achievement", "") or "").strip().upper()
        rank_grade = getattr(subject, "rank_grade", None)
        if group in REFLECTED_GROUPS and rank_grade not in (None, ""):
            grade = _to_int(rank_grade, -1)
            if 1 <= grade <= 9:
                regular.append(_summary(subject, GRADE_POINTS[grade], "rank_grade", index))
        elif achievement in CAREER_POINTS:
            career.append(_summary(subject, CAREER_POINTS[achievement], f"career_{achievement}", index))
    warnings: List[str] = []
    regular_avg = _weighted_average(regular)
    if regular_avg is None:
        return 0.0, None, [], ["공통·일반 반영교과 성적이 없어 학생부 정량점수를 산출할 수 없음"]
    career_avg = _weighted_average(career)
    if career_avg is None:
        career_avg = regular_avg
        warnings.append("진로선택 과목 없음: 공식요강 기준 공통·일반 평균점수를 진로선택 영역에 반영")
    regular_component = _truncate(regular_avg * 0.9)
    career_component = _truncate(career_avg * 0.1)
    average = _truncate(regular_component + career_component)
    record = _truncate(average * _to_float(config["record_multiplier"]))
    selected = regular + career
    percent = int(_to_float(config["record_multiplier"]) * 100)
    selected.append({"category": "학생부교과", "subject": f"공통·일반 90% + 진로 10% 평균 {average:.3f} × {percent}%", "point": record, "source": "official_record_formula"})
    return record, average, selected, warnings


def _practical_score(attendance: Dict[str, Any], config: Dict[str, Any]) -> float:
    practical_full = _to_float(config["practical_full"])
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(practical_full, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    events = tuple(config["practical_events"])
    raw_event_full = _to_float(config["raw_event_full"])
    raw_total_full = _to_float(config["raw_total_full"])
    if isinstance(scores, dict):
        raw_total = 0.0
        for event in events:
            raw = scores.get(event, scores.get(event.replace(" ", ""), raw_event_full))
            raw_total += min(raw_event_full, max(0.0, _to_float(raw)))
        return _truncate(raw_total / raw_total_full * practical_full)
    if isinstance(scores, list):
        raw_total = sum(min(raw_event_full, max(0.0, _to_float(score))) for score in scores[:len(events)])
        return _truncate(raw_total / raw_total_full * practical_full)
    return practical_full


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
    return SCHOOL_VIOLENCE_DEDUCTION.get(highest, 0.0), False, highest


def _evidence(config: Dict[str, Any]) -> List[str]:
    return [
        f"경기대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        *config["evidence"],
        "p.25: 본교 지원자격 미달 또는 실기고사 결시자는 불합격",
        "p.33-p.34: 공통·일반선택 90% + 진로선택 10%, 과목별 환산점수 표와 평균점수 산출식",
        "p.36: 체육실기우수자전형 학교폭력 조치사항 1호 0.1점, 2호 0.2점, 3호 0.3점, 4호 5점, 5호 10점, 6호 20점, 7호 30점, 8-9호 부적격",
    ]


def calc_kyonggi_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    config = _config(row)
    formula_key = str(config["formula_key"])
    record_full = _to_float(config["record_full"])
    practical_full = _to_float(config["practical_full"])
    record, average, selected, warnings = _record_score(transcript, attendance, normalize_category, config)
    practical = _practical_score(attendance, config)
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls("kyonggi_practical_absent_ineligible", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, record_full, practical_full, None, average, selected, formula_key, _evidence(config), ["실기고사 결시자는 불합격"])
    deduction, ineligible, measure = _school_violence(attendance)
    if ineligible:
        selected.append({"category": "학교폭력", "subject": f"{measure}호 조치사항", "point": None, "source": "official_ineligible"})
        return result_cls("kyonggi_school_violence_ineligible", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record, record_full, practical_full, None, average, selected, formula_key, _evidence(config), ["학교폭력 8호 또는 9호는 부적격"])
    if deduction:
        selected.append({"category": "학교폭력", "subject": f"{measure}호 조치사항 전형총점 감점", "point": -deduction, "source": "official_school_violence"})
    total = _truncate(record + practical - deduction)
    return result_cls("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record, record_full, practical_full, total, average, selected, formula_key, _evidence(config), warnings)
