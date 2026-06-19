#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""호서대학교 2027 수시 사회체육학과 실기전형 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List


UNIVERSITY = "호서대학교"
FORMULA_KEY = "HOSEO_2027_SOCIAL_PE_RECORD200_PRACTICAL800"
PDF_PATH = "source_files/pdfs_official/호서대학교/2027_호서대학교_수시모집요강.pdf"
PDF_SHA256 = "b9061b92f10c650fee8ee267ba3b4dfa4c95d78269f6becb60ed5bc0411afeb6"
OFFICIAL_URL = "https://ipsi.hoseo.ac.kr/submenu.do?menuurl=7dcKmGI5ZvQB9F1mAEBAGg%3D%3D"
ALLOWED_GROUPS = {"국어", "영어", "수학", "사회", "과학", "한국사"}
RECORD_POINTS_20 = [
    (1.00, 1.99, 200.0),
    (2.00, 2.49, 180.0),
    (2.50, 3.49, 160.0),
    (3.50, 4.49, 140.0),
    (4.50, 5.49, 120.0),
    (5.50, 6.49, 100.0),
    (6.50, 7.49, 80.0),
    (7.50, 8.49, 60.0),
    (8.50, 8.99, 40.0),
    (9.00, 9.00, 0.0),
]
VIOLENCE_DEDUCTIONS_20 = {1: 4, 2: 4, 3: 4, 4: 8, 5: 8, 6: 12, 7: 12, 8: 16, 9: 16}


def calc_hoseo_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    selected = _selected_subjects(transcript, normalize_category, attendance)
    if not selected:
        return result_cls(
            "missing_record_subjects",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            200.0,
            800.0,
            None,
            None,
            [],
            FORMULA_KEY,
            _evidence(),
            ["상위 12개 일반교과 및 진로선택 과목 산출 불가"],
        )
    avg_grade = _round2(sum(item["converted_grade"] for item in selected) / len(selected))
    record_score = _record_score(avg_grade)
    practical_score = _practical_score(attendance)
    violence = _school_violence_deduction(attendance)
    reflected = selected + [{"category": "실기", "subject": "실기고사", "point": practical_score}]
    if violence:
        reflected.append({"category": "학교폭력", "subject": "20% 반영비율 감점", "point": -violence})
    total = _round2(max(0.0, record_score + practical_score - violence))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        200.0,
        practical_score,
        total,
        avg_grade,
        reflected,
        FORMULA_KEY,
        _evidence(),
        [],
    )


def _selected_subjects(transcript: List[Any], normalize_category: Callable[[str], str], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for item in transcript:
        if not _include_semester(item, attendance):
            continue
        group = _group(item, normalize_category)
        if group not in ALLOWED_GROUPS:
            continue
        rank_grade = _to_float_or_none(getattr(item, "rank_grade", None))
        if rank_grade is not None and 1 <= rank_grade <= 9:
            regular.append(_subject_row(item, group, rank_grade))
            continue
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if achievement in {"A", "B", "C"}:
            career.append(_subject_row(item, group, _career_grade(item, achievement)))
    regular.sort(key=lambda row: (row["converted_grade"], row["subject"]))
    career.sort(key=lambda row: (row["converted_grade"], row["subject"]))
    selected = regular[:12] + career[:3]
    if len(career[:3]) < 3:
        selected.extend(regular[12 : 12 + (3 - len(career[:3]))])
    return selected[:15]


def _career_grade(item: Any, achievement: str) -> float:
    ratio = _to_float_or_none(getattr(item, "achievement_ratio", None))
    if ratio is None:
        ratio = _to_float_or_none(getattr(item, "achievement_percentage", None))
    if ratio is None:
        ratio = _to_float_or_none(getattr(item, "achievement_distribution", None))
    ratio = 0.0 if ratio is None else ratio
    base = {"A": 1.0, "B": 3.0, "C": 5.0}[achievement]
    return _round2(base + ratio / 100.0)


def _record_score(avg_grade: float) -> float:
    for low, high, point in RECORD_POINTS_20:
        if low <= avg_grade <= high:
            return point
    return 0.0


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return _round2(min(800.0, max(0.0, _to_float(attendance.get("practical_score")))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        values = [_to_float(value) for value in scores.values()]
    elif isinstance(scores, list):
        values = [_to_float(value) for value in scores]
    else:
        return 800.0
    if not values:
        return 0.0
    return _round2(min(800.0, max(0.0, (sum(values) / len(values)) * 8.0)))


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if raw in (None, ""):
        return 0.0
    values = raw if isinstance(raw, list) else [raw]
    measures = [int(float(value)) for value in values if value not in (None, "")]
    return float(max([VIOLENCE_DEDUCTIONS_20.get(measure, 0) for measure in measures], default=0))


def _subject_row(item: Any, group: str, converted_grade: float) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 0), 0.0),
        "converted_grade": converted_grade,
    }


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    text = f"{getattr(item, 'category', '') or ''} {getattr(item, 'subject', '') or ''}"
    if "한국사" in text:
        return "한국사"
    if "역사" in text or "윤리" in text or "도덕" in text:
        return "사회"
    return normalize_category(str(getattr(item, "category", "") or ""))


def _include_semester(item: Any, attendance: Dict[str, Any]) -> bool:
    grade_semester = (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0))
    if grade_semester <= (3, 1):
        return True
    return grade_semester == (3, 2) and bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))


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
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강 최종 PDF(2026-06-11 수정 낱장): {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"입학처 공식 수시 모집요강 페이지: {OFFICIAL_URL}",
        "p.34: 사회체육학과 실기전형은 학생부 교과성적 20%(200점) + 실기고사 80%(800점), 수능최저 미반영",
        "p.46: 2027년 졸업예정자는 3학년 1학기까지, 2027년 이전 졸업자는 3학년 2학기까지 학생부 반영",
        "p.46-p.48: 국어/영어/수학/사회/과학/한국사 석차등급 상위 12과목 + 진로 상위 3과목 평균석차등급 산출, 20% 반영표 적용",
        "p.55-p.56: 사회체육학과 실기 종목은 제자리멀리뛰기, 10M 왕복달리기(40M), 메디신볼 던지기",
        "p.56: 실기성적 계산 방법은 (3종목 합산 점수) / 3 * 8",
        "p.59: 학교폭력 조치사항은 실기/실적 정량평가에 반영, 20% 열 기준 1~3호 4점, 4~5호 8점, 6~7호 12점, 8~9호 16점 감점",
    ]
