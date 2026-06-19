#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""국립창원대학교 2027 수시 체육학과 예체능전형 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "창원대학교"
FORMULA_KEY = "CHANGWON_2027_ATHLETICS_RECORD300_PRACTICAL700"
PDF_PATH = "source_files/pdfs_official/창원대학교/2027_창원대학교_수시모집요강.pdf"
PDF_SHA256 = "50cce29e517aef565019f43e9d788f42cf82e416890d201c28ead39d774197c5"
OFFICIAL_URL = "https://www.changwon.ac.kr/ipsi/cm/cntnts/cntntsView.do?cntntsId=4590&mi=12008"
GRADE_POINTS_300 = {1: 300.0, 2: 297.0, 3: 294.0, 4: 291.0, 5: 285.0, 6: 279.0, 7: 270.0, 8: 261.0, 9: 249.0}
CAREER_TO_GRADE = {"A": 1, "B": 4, "C": 7}
VIOLENCE_DEDUCTIONS = {4: 30.0, 5: 30.0, 6: 50.0, 7: 50.0, 8: 100.0, 9: 100.0}


def calc_changwon_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    selected, record_score, avg_grade, warnings = _record_score(transcript, normalize_category)
    if record_score is None:
        return result_cls(
            "missing_record_subjects",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            300.0,
            700.0,
            None,
            None,
            selected,
            FORMULA_KEY,
            _evidence(),
            warnings,
        )
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls(
            "changwon_practical_absent_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            record_score,
            300.0,
            700.0,
            None,
            avg_grade,
            selected,
            FORMULA_KEY,
            _evidence(),
            ["실기고사 결시자 및 체육학과 세부종목 결시자는 불합격"],
        )
    practical_score = _practical_score(attendance)
    violence_deduction = _school_violence(attendance)
    if violence_deduction:
        selected.append({"category": "학교폭력", "subject": "최고 호수 감점", "point": -violence_deduction})
    total = _round3(max(0.0, record_score + practical_score - violence_deduction))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        300.0,
        practical_score,
        total,
        avg_grade,
        selected,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _record_score(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float | None, float | None, List[str]]:
    regular_rows: List[Dict[str, Any]] = []
    career_rows: List[Dict[str, Any]] = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        if not _allowed_group(item, group):
            continue
        rank_grade = getattr(item, "rank_grade", None)
        if rank_grade not in (None, ""):
            grade = int(float(rank_grade))
            if grade in GRADE_POINTS_300:
                regular_rows.append(_subject_row(item, group, grade, GRADE_POINTS_300[grade]))
        else:
            achievement = str(getattr(item, "achievement", "") or "").strip().upper()
            if achievement not in CAREER_TO_GRADE:
                continue
            grade = CAREER_TO_GRADE[achievement]
            if grade in GRADE_POINTS_300:
                career_rows.append(_subject_row(item, group, grade, GRADE_POINTS_300[grade]))
    rows = regular_rows + _select_career_rows(career_rows)
    if not rows:
        return [], None, None, ["예체능계열 반영교과 석차등급/성취도 과목이 없어 산출 불가"]
    score = _weighted_average(rows, "grade_point")
    avg_grade = _weighted_average(rows, "converted_grade")
    return rows, _round3(score), _round3(avg_grade), []


def _select_career_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def sort_key(row: Dict[str, Any]) -> Tuple[float, float, str]:
        grade = float(row["converted_grade"])
        credit = float(row["credit"])
        credit_key = -credit if grade == 1 else credit
        return grade, credit_key, str(row["subject"])

    return sorted(rows, key=sort_key)[:3]


def _allowed_group(item: Any, group: str) -> bool:
    grade = int(getattr(item, "grade", 0) or 0)
    if grade <= 1:
        return group in {"국어", "수학", "영어", "사회", "과학"}
    return group in {"국어", "수학", "영어", "사회"}


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    subject = str(getattr(item, "subject", "") or "")
    if "한국사" in f"{raw} {subject}":
        return "한국사"
    if "역사" in f"{raw} {subject}" or "윤리" in f"{raw} {subject}" or "도덕" in f"{raw} {subject}":
        return "사회"
    normalized = normalize_category(raw)
    return normalized if normalized in {"국어", "수학", "영어", "사회", "과학"} else "기타"


def _subject_row(item: Any, group: str, converted_grade: int, grade_point: float) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 0), 0.0),
        "converted_grade": converted_grade,
        "grade_point": grade_point,
    }


def _include_semester(item: Any) -> bool:
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= (3, 1)


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _round3(min(700.0, max(0.0, _to_float(attendance.get("practical_score")))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _round3(min(700.0, max(0.0, sum(_to_float(value) for value in scores.values()))))
    if isinstance(scores, list):
        return _round3(min(700.0, max(0.0, sum(_to_float(value) for value in scores))))
    return 700.0


def _school_violence(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    if not measures:
        return 0.0
    return VIOLENCE_DEDUCTIONS.get(max(measures), 0.0)


def _weighted_average(rows: List[Dict[str, Any]], field: str) -> float:
    credit_sum = sum(max(0.0, float(row["credit"])) for row in rows)
    if credit_sum <= 0:
        return sum(float(row[field]) for row in rows) / len(rows)
    return sum(float(row[field]) * max(0.0, float(row["credit"])) for row in rows) / credit_sum


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _round3(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"입학처 공식 모집요강 페이지: {OFFICIAL_URL}",
        "p.23: 실기/실적 예체능전형 체육학과 학생부 교과성적 300점 + 실기고사 700점, 총점 1000점, 수능최저 없음",
        "p.23-p.24: 체육학과 실기 분야별 세부종목 총 700점, 세부종목 결시 시 불합격",
        "p.56: 예체능계열 반영교과는 1학년 국어/수학/영어/사회/과학, 2~3학년 국어/수학/영어/사회, 3학년 1학기까지. 한국사 별도 명시 없음",
        "p.57: 300점 만점 등급점수표 1=300, 2=297, 3=294, 4=291, 5=285, 6=279, 7=270, 8=261, 9=249",
        "p.57: 진로선택과목은 상위 3개 과목, A=1등급/B=4등급/C이하=7등급 환산",
        "p.57: 상위과목 기준은 A 과목 이수단위 큰 것, B·C 과목 이수단위 작은 것 우선 반영",
        "p.60: 학교폭력 조치사항은 총점 1000점에서 4~5호 30점, 6~7호 50점, 8~9호 100점 감점, 2가지 이상은 최고 호수 반영",
    ]
