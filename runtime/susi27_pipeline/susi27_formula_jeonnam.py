#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""전남대학교 2027 수시 체육교육과 예체능실기 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from math import floor
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "전남대학교"
FORMULA_KEY = "JEONNAM_2027_PE_EDU_RECORD800_PRACTICAL200"
PDF_PATH = "source_files/pdfs_official/전남대학교/2027_전남대학교_수시모집요강.pdf"
PDF_SHA256 = "4001f0044701c305fb25b82613845b0c1644081db7d263487cd7137bad0baae2"
OFFICIAL_URL = "https://admission.jnu.ac.kr/Data/tmfiles/admission/doc/2027/2027-susi-0529.pdf"
ALLOWED_GROUPS = {"국어", "영어", "수학", "한국사"}
GRADE_POINTS = {1: 100.0, 2: 95.0, 3: 90.0, 4: 85.0, 5: 80.0, 6: 75.0, 7: 70.0, 8: 65.0, 9: 0.0}
CAREER_POINTS = {"A": 15.0, "B": 9.0, "C": 3.0}
VIOLENCE_DEDUCTIONS = {1: 5.0, 2: 5.0, 3: 5.0, 4: 10.0, 5: 10.0, 6: 20.0, 7: 20.0, 8: 20.0, 9: 20.0}


def calc_jeonnam_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    selected, regular_score, regular_real_score, avg_grade, warnings = _regular_score(transcript, normalize_category)
    if regular_score is None or regular_real_score is None:
        return result_cls(
            "missing_record_subjects",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            800.0,
            200.0,
            None,
            None,
            selected,
            FORMULA_KEY,
            _evidence(),
            warnings,
        )

    career_score, career_rows, career_warnings = _career_score(transcript, regular_real_score, attendance, normalize_category)
    attendance_score, attendance_days = _attendance_score(attendance)
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls(
            "practical_absent_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            _round3(regular_score + career_score + attendance_score),
            800.0,
            200.0,
            None,
            avg_grade,
            selected + career_rows,
            FORMULA_KEY,
            _evidence(),
            warnings + career_warnings + ["실기 미응시자 및 실기 과제 일부 결시자는 불합격"],
        )
    practical_score = _practical_score(attendance)
    violence_deduction, violence_warning = _school_violence(attendance)
    warnings.extend(career_warnings)
    if violence_warning:
        warnings.append(violence_warning)

    record_score = _round3(regular_score + career_score + attendance_score)
    total = _round3(max(0.0, record_score + practical_score - violence_deduction))
    selected_items = selected + career_rows
    selected_items.append({"category": "교과", "subject": "석차등급산출과목 환산", "point": regular_score})
    selected_items.append({"category": "진로", "subject": "상위 3과목 또는 비교내신", "point": career_score})
    selected_items.append({"category": "출결", "subject": f"미인정 결석 환산 {attendance_days}일", "point": attendance_score})
    if violence_deduction:
        selected_items.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -violence_deduction})

    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        800.0,
        practical_score,
        total,
        avg_grade,
        selected_items,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _regular_score(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float | None, float | None, float | None, List[str]]:
    rows: List[Dict[str, Any]] = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        if group not in ALLOWED_GROUPS:
            continue
        rank_grade = getattr(item, "rank_grade", None)
        if rank_grade in (None, ""):
            continue
        grade = int(float(rank_grade))
        if grade in GRADE_POINTS:
            rows.append(_subject_row(item, group, grade, GRADE_POINTS[grade], None))
    if not rows:
        return [], None, None, None, ["체육교육과 반영교과 석차등급 과목이 없어 산출 불가"]
    avg_grade = _weighted_average(rows, "converted_grade")
    avg_points = _weighted_average(rows, "grade_point")
    real_score = _truncate10(avg_points * 1.8)
    score = _round3(528.0 + real_score)
    return rows, score, real_score, _round3(avg_grade), []


def _career_score(
    transcript: List[Any],
    regular_real_score: float,
    attendance: Dict[str, Any],
    normalize_category: Callable[[str], str],
) -> Tuple[float, List[Dict[str, Any]], List[str]]:
    rows: List[Dict[str, Any]] = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if group in ALLOWED_GROUPS and achievement in CAREER_POINTS and getattr(item, "rank_grade", None) in (None, ""):
            rows.append(_subject_row(item, group, None, CAREER_POINTS[achievement], achievement))
    rows.sort(key=lambda row: (-row["grade_point"], -row["credit"], row["subject"]))
    selected = rows[:3]
    legacy = bool(attendance.get("jeonnam_career_comparison") or attendance.get("career_comparison") or len(selected) < 3)
    if legacy:
        score = max(2.4, _round2(regular_real_score * 0.06666))
        return score, selected, ["진로선택 3과목 미만/비교내신 대상은 공식 비교내신 산식 적용"]
    score = _round3(sum(row["grade_point"] for row in selected) / 3.0 * 0.8)
    return score, selected, []


def _attendance_score(attendance: Dict[str, Any]) -> Tuple[float, int]:
    absent = int(_to_float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0))))
    late = _to_float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)))
    early = _to_float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)))
    result = _to_float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)))
    days = min(21, absent + floor((late + early + result) / 3.0))
    score = _round3(72.0 + (1.0 - days / 21.0) * 8.0)
    return score, days


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _round3(min(200.0, max(0.0, _to_float(attendance.get("practical_score")))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        raw = sum(_to_float(value) for value in scores.values())
        return _round3(min(200.0, max(0.0, raw * 0.5)))
    if isinstance(scores, list):
        raw = sum(_to_float(value) for value in scores[:4])
        return _round3(min(200.0, max(0.0, raw * 0.5)))
    return 200.0


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, str | None]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    deductions = [VIOLENCE_DEDUCTIONS.get(int(float(value)), 0.0) for value in raw if value not in (None, "")]
    if not deductions:
        return 0.0, None
    deduction = min(20.0, sum(deductions))
    warning = "학교폭력 다회 조치사항은 누적 적용하되 최고 감점 20점으로 제한"
    return deduction, warning if len(deductions) > 1 else None


def _subject_row(item: Any, group: str, converted_grade: int | None, grade_point: float, achievement: str | None) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 0), 0.0),
        "converted_grade": converted_grade,
        "converted_achievement": achievement,
        "grade_point": grade_point,
    }


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    subject = str(getattr(item, "subject", "") or "")
    if "한국사" in f"{raw} {subject}":
        return "한국사"
    normalized = normalize_category(raw)
    return normalized if normalized in {"국어", "영어", "수학"} else "기타"


def _include_semester(item: Any) -> bool:
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= (3, 1)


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


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _round3(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _truncate10(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.0000000001"), rounding="ROUND_DOWN"))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"입학처 공식 Viewer/PDF 다운로드: {OFFICIAL_URL}",
        "p.38: 학생부교과(예체능실기) 체육교육과 모집 23명, 학생부 800점 + 실기 200점, 총점 1000점",
        "p.38: 체육교육과 수능최저학력기준은 국어/수학/영어/탐구(1과목) 중 2개 영역 합 7등급 이내",
        "p.47-p.48: 예체능실기 학생부 800점은 석차등급산출과목 528+180, 진로선택 12, 출결 72+8",
        "p.48: 체육교육과 반영교과는 국어, 영어, 수학, 한국사",
        "p.49: 진로선택은 성취도 상위 3과목 A=15/B=9/C=3 평균에 0.8을 곱해 최대 12점",
        "p.50: 출결은 미인정 결석과 미인정 지각/조퇴/결과 3회=1일, 21일 cap, 72+(1-결석일수/21)*8",
        "p.55-p.56: 체육교육과 실기 과제는 100m달리기, 지그재그런, 체조, 축구 각 25%, 실기 총 200점",
        "p.59: 학교폭력 학생부교과/실기실적 일괄감점 1~3호 5점, 4~5호 10점, 6~9호 20점, 다회 누적은 최고 20점",
    ]
