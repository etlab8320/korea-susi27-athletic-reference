#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""원광대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "원광대학교"
PDF_PATH = "source_files/pdfs_official/원광대학교/2027_원광대학교_수시모집요강.pdf"
PDF_SHA256 = "89ec8e9eeb2a305462b50abe5a4d8e24f825e931d31856e28ddd79f2f324fd95"
OFFICIAL_URL = (
    "https://ipsi.wku.ac.kr/file/download.do?sfn=20260609065731555_2027%ED%95%99%EB%85%84%EB%8F%84+"
    "%EC%9B%90%EA%B4%91%EB%8C%80%ED%95%99%EA%B5%90+%EC%88%98%EC%8B%9C%EB%AA%A8%EC%A7%91%EC%9A%94%EA%B0%95_low.pdf"
)
FORMULA_KEY = "WONKWANG_2027_PRACTICAL_RECORD600_PRACTICAL1000"
NON_CALC_KEY = "WONKWANG_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"
ALLOWED_GROUPS = {"국어", "영어", "수학", "사회", "과학"}
CAREER_GRADES = {"A": 1.0, "B": 3.0, "C": 5.0}
VIOLENCE_DEDUCTIONS = {1: 0.0, 2: 0.0, 3: 20.0, 4: 40.0, 5: 40.0, 6: 60.0, 7: 60.0}


def calc_wonkwang_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    track = str(row.get("admission_track", "") or "")
    if "학생부종합" in track:
        return _non_calculation(row, result_cls)

    selected, course_score, avg_grade, warnings = _course_score(transcript, attendance, normalize_category)
    if course_score is None:
        return result_cls(
            "missing_record_subjects",
            UNIVERSITY,
            row.get("department", ""),
            track,
            None,
            600.0,
            1000.0,
            None,
            None,
            selected,
            FORMULA_KEY,
            _evidence(),
            warnings,
        )

    attendance_score = _attendance_score(attendance)
    record_score = _round(course_score + attendance_score)
    practical_score = _practical_score(row, attendance)
    violence_deduction, violence_status, violence_warnings = _school_violence(attendance)
    warnings.extend(violence_warnings)

    selected.append({"category": "교과", "subject": "공식 교과성적 환산", "point": course_score})
    selected.append({"category": "출결", "subject": "미인정 결석 환산", "point": attendance_score})
    if violence_deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -violence_deduction})

    if violence_status:
        return result_cls(
            violence_status,
            UNIVERSITY,
            row.get("department", ""),
            track,
            record_score,
            600.0,
            practical_score,
            None,
            avg_grade,
            selected,
            FORMULA_KEY,
            _evidence(),
            warnings,
        )

    total = _round(max(0.0, record_score + practical_score - violence_deduction))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        track,
        record_score,
        600.0,
        practical_score,
        total,
        avg_grade,
        selected,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    return result_cls(
        "non_calculation_track",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        [],
        NON_CALC_KEY,
        _evidence() + ["학생부종합은 서류평가 정성 전형으로 정량 교과점수 자동 산출 대상이 아님"],
        ["학생부종합 전형은 정성평가 전형이므로 정량 산식 계산에서 제외"],
    )


def _course_score(
    transcript: List[Any],
    attendance: Dict[str, Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float | None, float | None, List[str]]:
    regular = _regular_subjects(transcript, normalize_category)
    career = _career_subjects(transcript, normalize_category)
    warnings: List[str] = []
    if not regular:
        return [], None, None, ["반영 가능한 석차등급 교과목이 없어 학생부 교과점수 산출 불가"]

    regular_avg = _weighted_average(regular, "converted_grade")
    selected = regular + career
    legacy = bool(attendance.get("wonkwang_legacy_2021_or_before") or attendance.get("legacy_2021_or_before"))
    if career and not legacy:
        career_avg = _weighted_average(career, "converted_grade")
        score = (9.0 - regular_avg) * 8.75 + (9.0 - career_avg) * 2.5 + 500.0
    else:
        score = (9.0 - regular_avg) * 11.25 + 500.0
        if not career:
            warnings.append("진로선택 성취도 입력이 없어 2015 개정 이전 공식 산식으로 계산")
    return selected, _round(min(590.0, max(500.0, score))), _round(regular_avg), warnings


def _regular_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    rows = []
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
        if 1 <= grade <= 9:
            rows.append(_subject_row(item, group, grade))
    return rows


def _career_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    rows = []
    for item in transcript:
        if not _include_semester(item):
            continue
        group = _group(item, normalize_category)
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if group in ALLOWED_GROUPS and achievement in CAREER_GRADES:
            rows.append(_subject_row(item, group, CAREER_GRADES[achievement], achievement))
    return rows


def _subject_row(item: Any, group: str, converted_grade: float, achievement: str | None = None) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 0), 0.0),
        "converted_grade": float(converted_grade),
        "converted_achievement": achievement,
    }


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    subject = str(getattr(item, "subject", "") or "")
    joined = f"{raw} {subject}"
    if "한국사" in joined or "역사" in joined or "윤리" in joined or "도덕" in joined:
        return "사회"
    normalized = normalize_category(raw)
    return normalized if normalized in ALLOWED_GROUPS else "기타"


def _include_semester(item: Any) -> bool:
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= (3, 1)


def _weighted_average(rows: List[Dict[str, Any]], field: str) -> float:
    credit_sum = sum(max(0.0, float(row["credit"])) for row in rows)
    if credit_sum <= 0:
        return sum(float(row[field]) for row in rows) / len(rows)
    return sum(float(row[field]) * max(0.0, float(row["credit"])) for row in rows) / credit_sum


def _attendance_score(attendance: Dict[str, Any]) -> float:
    days = _to_float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)), 0.0)
    if days <= 3:
        return 10.0
    if days <= 6:
        return 8.0
    if days <= 15:
        return 6.0
    if days <= 30:
        return 4.0
    if days <= 49:
        return 2.0
    return 0.0


def _practical_score(row: Dict[str, Any], attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return _round(min(1000.0, max(0.0, _to_float(attendance.get("practical_score")))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _round(min(1000.0, max(0.0, sum(_to_float(value) for value in scores.values()))))
    if isinstance(scores, list):
        event_count = 2 if "체육교육" in str(row.get("department", "")) else 3
        return _round(min(1000.0, max(0.0, sum(_to_float(value) for value in scores[:event_count]))))
    return 1000.0


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, str | None, List[str]]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    if not measures:
        return 0.0, None, []
    if any(measure >= 8 for measure in measures):
        return 0.0, "school_violence_ineligible", ["학교폭력 8~9호 조치사항은 부적격"]
    deduction = sum(VIOLENCE_DEDUCTIONS.get(measure, 0.0) for measure in measures)
    if deduction >= 80.0:
        return deduction, "school_violence_ineligible", ["학교폭력 조치사항 합산 감점 80점 이상으로 부적격"]
    return deduction, None, []


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _round(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        f"입학처 공식 다운로드와 active PDF SHA 일치: {OFFICIAL_URL}",
        "p.62: 실기전형 체육교육과/스포츠과학부 교과 590점 + 출결 10점 + 실기 1000점, 총점 1600점",
        "p.62: 체육교육과는 수능최저 적용, 스포츠과학부는 수능최저 없음",
        "p.72-p.73: 국어/영어/수학/사회(한국사 포함)/과학 전 과목, 3학년 1학기까지, 석차등급 및 진로선택 A/B/C 환산",
        "p.73: 2015 개정 이후 교과성적 산식은 (9-석차등급평균)*8.75 + (9-진로선택등급평균)*2.5 + 500",
        "p.73: 출결은 미인정 결석만 반영하며 0~3일 10점, 4~6일 8점, 7~15일 6점, 16~30일 4점, 31~49일 2점, 50일 이상 0점",
        "p.63: 스포츠과학부 실기 3종목 지그재그달리기 400점, 제자리멀리뛰기 300점, 앉아윗몸앞으로굽히기 300점",
        "p.64: 체육교육과 실기 2종목 지그재그달리기 500점, 배구 토스 500점",
        "p.76: 학교폭력 조치사항은 3호 20점, 4~5호 40점, 6~7호 60점 감점, 8~9호 부적격",
    ]
