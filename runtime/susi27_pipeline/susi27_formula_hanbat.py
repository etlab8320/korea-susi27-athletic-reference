#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""국립한밭대학교 2027 수시 빅데이터헬스케어융합학과 학생부교과 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN
from typing import Any, Callable, Dict, List


UNIVERSITY = "한밭대학교"
FORMULA_KEY = "HANBAT_2027_BIGDATA_HEALTHCARE_RECORD545"
PDF_PATH = "source_files/pdfs_official/한밭대학교/2027_한밭대학교_수시모집요강.pdf"
PDF_SHA256 = "ed3b73b6664494e27ab47aa1f0bae6a1a61ee7d5bbdfaa38ad3ffdb1881e9078"
OFFICIAL_URL = "https://www.hanbat.ac.kr"
GRADE_POINTS = {1: 10.0, 2: 9.7, 3: 9.5, 4: 9.3, 5: 9.1, 6: 8.0, 7: 5.5, 8: 3.3, 9: 2.0}
CAREER_POINTS = {"A": 10.0, "B": 9.5, "C": 9.1}
GROUP_RULES = {
    "국어": {"limit": 3, "weight": 0.20},
    "영어": {"limit": 3, "weight": 0.25},
    "수학": {"limit": 3, "weight": 0.30},
    "사회과학": {"limit": 4, "weight": 0.25},
}
ATTENDANCE_POINTS = [(0, 50.0), (2, 48.0), (6, 45.0), (10, 40.0)]
VIOLENCE_DEDUCTIONS = {1: 10, 2: 10, 3: 10, 4: 25, 5: 25, 6: 50, 7: 50, 8: 100, 9: 100}


def calc_hanbat_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    selected = _regular_subjects(transcript, normalize_category, attendance)
    career = _career_subjects(transcript, normalize_category, attendance)
    if not selected:
        return result_cls(
            "missing_record_subjects",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            545.0,
            0.0,
            None,
            None,
            [],
            FORMULA_KEY,
            _evidence(),
            ["반영 가능한 일반교과 석차등급 과목이 없어 산출 불가"],
        )
    a_score = _round3(sum(_group_average(selected, key) * spec["weight"] for key, spec in GROUP_RULES.items()))
    b_score = _round3(sum(item["point"] for item in career) / len(career))
    credit_weight = _credit_weight(transcript, normalize_category, attendance)
    subject_score = _round3((a_score * 40.0 + b_score * 5.0) * credit_weight)
    attendance_score = _attendance_score(attendance)
    violence_deduction = _school_violence_deduction(attendance)
    reflected = selected + career + [{"category": "출결", "subject": "비교과 출결", "point": attendance_score}]
    if violence_deduction:
        reflected.append({"category": "학교폭력", "subject": "최고 호수 감점", "point": -violence_deduction})
    total = _round3(max(0.0, subject_score + attendance_score - violence_deduction))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        total,
        545.0,
        0.0,
        total,
        a_score,
        reflected,
        FORMULA_KEY,
        _evidence(),
        [],
    )


def _regular_subjects(transcript: List[Any], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    buckets = {key: [] for key in GROUP_RULES}
    for item in transcript:
        if not _include_semester(item, attendance):
            continue
        group = _group(item, normalize_category)
        if group not in buckets:
            continue
        rank_grade = _to_int(getattr(item, "rank_grade", None))
        if rank_grade not in GRADE_POINTS:
            continue
        buckets[group].append(_subject_row(item, group, rank_grade, GRADE_POINTS[rank_grade]))
    for group, spec in GROUP_RULES.items():
        rows = sorted(buckets[group], key=lambda row: (-row["point"], -row["credit"], row["subject"]))
        selected.extend(rows[: spec["limit"]])
        for idx in range(max(0, spec["limit"] - len(rows))):
            selected.append({"category": group, "subject": f"부족과목{idx + 1}", "credit": 0.0, "converted_grade": 9, "point": 2.0})
    return selected


def _career_subjects(transcript: List[Any], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for item in transcript:
        if not _include_semester(item, attendance):
            continue
        group = _group(item, normalize_category)
        if group not in {"국어", "영어", "수학", "사회과학"}:
            continue
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if achievement not in CAREER_POINTS:
            continue
        rows.append(_subject_row(item, group, {"A": 1, "B": 3, "C": 5}[achievement], CAREER_POINTS[achievement]))
    rows.sort(key=lambda row: (-row["point"], -row["credit"], row["subject"]))
    selected = rows[:3]
    for idx in range(max(0, 3 - len(selected))):
        selected.append({"category": "진로선택", "subject": f"부족과목{idx + 1}", "credit": 0.0, "converted_grade": 5, "point": 9.1})
    return selected


def _group_average(rows: List[Dict[str, Any]], group: str) -> float:
    values = [row["point"] for row in rows if row["category"] == group]
    return sum(values) / len(values)


def _credit_weight(transcript: List[Any], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> float:
    total = 0.0
    for item in transcript:
        if not _include_semester(item, attendance):
            continue
        if _group(item, normalize_category) in {"국어", "영어", "수학", "사회과학"}:
            total += max(0.0, _to_float(getattr(item, "credit", 0), 0.0))
    return 1.1 if total >= 100.0 else 1.0


def _attendance_score(attendance: Dict[str, Any]) -> float:
    days = _to_float(attendance.get("unexcused_absence_days"), 0.0)
    events = (
        _to_float(attendance.get("unexcused_late"), 0.0)
        + _to_float(attendance.get("unexcused_early_leave"), 0.0)
        + _to_float(attendance.get("unexcused_result"), 0.0)
    )
    absence_days = int(days + events // 3)
    for maximum, point in ATTENDANCE_POINTS:
        if absence_days <= maximum:
            return point
    return 30.0


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if raw in (None, ""):
        return 0.0
    values = raw if isinstance(raw, list) else [raw]
    measures = [int(float(value)) for value in values if value not in (None, "")]
    return float(max([VIOLENCE_DEDUCTIONS.get(measure, 0) for measure in measures], default=0))


def _subject_row(item: Any, group: str, converted_grade: int, point: float) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 0), 0.0),
        "converted_grade": converted_grade,
        "point": point,
    }


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    text = f"{getattr(item, 'category', '') or ''} {getattr(item, 'subject', '') or ''}"
    if any(token in text for token in ["사회", "과학", "역사", "윤리", "도덕", "한국사"]):
        return "사회과학"
    normalized = normalize_category(str(getattr(item, "category", "") or ""))
    return normalized if normalized in {"국어", "영어", "수학"} else "기타"


def _include_semester(item: Any, attendance: Dict[str, Any]) -> bool:
    limit = (3, 2) if attendance.get("is_graduate") or attendance.get("include_grade3_semester2") else (3, 1)
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= limit


def _to_int(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _round3(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _truncate2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_DOWN))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"입학처 공식 페이지: {OFFICIAL_URL}",
        "p.64: 학생부교과(일반), 지역인재(교과)는 일반교과 80%, 진로선택 10%, 비교과 출결 10%, 최고점 545점",
        "p.64-p.65: 공통/일반선택은 국어·수학·영어 각 상위 3과목, 사회·과학 상위 4과목, 진로선택 상위 3과목",
        "p.65: 빅데이터헬스케어융합학과 교과군 반영비율은 국어 20%, 영어 25%, 수학 30%, 사회·과학 25%",
        "p.66-p.67: 등급점수 1=10, 2=9.7, 3=9.5, 4=9.3, 5=9.1, 6=8, 7=5.5, 8=3.3, 9=2; 진로 A=10/B=9.5/C=9.1",
        "p.67: 산출식은 {(일반교과 평균등급점수 A×40)+(진로선택 평균등급점수 B×5)}×가중치 C",
        "p.67: 국어/영어/수학/사회/과학 총 이수단위 100 이상이면 가중치 1.1, 100 미만이면 1.0",
        "p.68: 비교과 출결은 0일 50점, 2일 이하 48점, 3~6일 45점, 7~10일 40점, 11일 이상 30점",
        "p.70: 학교폭력은 다수 기재 시 가장 높은 호수 적용, 1~3호 10점, 4~5호 25점, 6~7호 50점, 8~9호 100점 감점",
    ]
