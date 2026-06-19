#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""대구가톨릭대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "대구가톨릭대학교"
PDF_PATH = "source_files/pdfs_official/대구가톨릭대학교/2027_대구가톨릭대학교_수시모집요강.pdf"
FORMULA_KEY = "DAEGU_CATHOLIC_2027_RECORD80_ATT20_OFFICIAL"
GROUPS = {"국어", "수학", "영어", "사회", "한국사", "과학"}
GRADE_POINTS = {1: 100.0, 2: 99.2, 3: 97.8, 4: 95.4, 5: 92.0, 6: 88.0, 7: 84.6, 8: 82.2, 9: 80.0}
CAREER_GRADE = {"A": 1, "B": 3, "C": 5}
STUDENT_RECORD_FULL = {"교과": 500.0, "기회균형": 500.0, "기회균형선발": 500.0, "농어촌": 500.0, "실기일반": 200.0}
COURSE_MULTIPLIER = {"교과": 4.0, "기회균형": 4.0, "기회균형선발": 4.0, "농어촌": 4.0, "실기일반": 1.6}
ATTENDANCE_FULL = {"교과": 100.0, "기회균형": 100.0, "기회균형선발": 100.0, "농어촌": 100.0, "실기일반": 40.0}
PRACTICAL_FULL = {"실기일반": 800.0}
BONUS_TRACKS = {"교과", "기회균형", "기회균형선발"}


def _round(value: float, places: str = "0.01") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _track(row: Dict[str, Any]) -> str:
    return str(row.get("admission_track", "") or "")


def _category(item: Any, normalize_category: Callable[[str], str]) -> str:
    return normalize_category(str(getattr(item, "category", "") or ""))


def _career_item(item: Any) -> Tuple[int | None, str]:
    achievement = str(getattr(item, "achievement", "") or "").strip().upper()
    if achievement not in CAREER_GRADE:
        return None, ""
    return CAREER_GRADE[achievement], achievement


def _subject_rows(
    row: Dict[str, Any],
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> List[Dict[str, Any]]:
    is_life_sports = row.get("department") == "생활체육학과"
    candidates: List[Dict[str, Any]] = []
    for item in transcript:
        if (int(getattr(item, "grade", 0)), int(getattr(item, "semester", 0))) > (3, 1):
            continue
        category = _category(item, normalize_category)
        if category not in GROUPS:
            continue
        converted = None
        source = "common_general_rank_grade"
        achievement = None
        if getattr(item, "rank_grade", None) is not None:
            converted = int(item.rank_grade)
        else:
            converted, achievement = _career_item(item)
            source = "career_achievement"
        if converted not in GRADE_POINTS:
            continue
        candidates.append({
            "grade": int(getattr(item, "grade", 0)),
            "semester": int(getattr(item, "semester", 0)),
            "category": category,
            "subject": str(getattr(item, "subject", "") or ""),
            "credit": _to_float(getattr(item, "credit", 1), 1.0),
            "converted_grade": converted,
            "point": GRADE_POINTS[converted],
            "source": source,
            "achievement": achievement,
        })
    if is_life_sports:
        return _select_life_sports(candidates)
    return _select_general(candidates)


def _all_regular_rank_grades_are_nine(selected: List[Dict[str, Any]]) -> bool:
    regular = [item for item in selected if item["source"] == "common_general_rank_grade"]
    return bool(regular) and all(int(item["converted_grade"]) == 9 for item in regular)


def _select_general(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    regular = [item for item in candidates if item["source"] == "common_general_rank_grade"]
    career = [item for item in candidates if item["source"] == "career_achievement"]
    regular.sort(key=lambda item: (-item["point"], -item["credit"], item["subject"]))
    career.sort(key=lambda item: (-item["point"], -item["credit"], item["subject"]))
    return regular[:8] + career[:4]


def _select_life_sports(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    career_count = 0
    ordered = sorted(candidates, key=lambda item: (-item["point"], -item["credit"], item["subject"]))
    for item in ordered:
        if item["source"] == "career_achievement":
            if career_count >= 2:
                continue
            career_count += 1
        selected.append(item)
        if len(selected) == 8:
            break
    return selected


def _course_bonus(track: str, transcript: List[Any], attendance: Dict[str, Any], normalize_category: Callable[[str], str]) -> float:
    explicit = attendance.get("daegu_catholic_course_bonus", attendance.get("course_bonus"))
    if explicit not in (None, ""):
        return _to_float(explicit)
    if track not in BONUS_TRACKS:
        return 0.0
    bonus = 0.0
    for semester in (1, 2):
        credits = 0.0
        for item in transcript:
            if int(getattr(item, "grade", 0)) != 2 or int(getattr(item, "semester", 0)) != semester:
                continue
            if getattr(item, "rank_grade", None) is None:
                continue
            if _category(item, normalize_category) in {"국어", "수학", "영어"}:
                credits += _to_float(getattr(item, "credit", 1), 1.0)
        if credits >= 8:
            bonus += 4.0
    return bonus


def _attendance_days(attendance: Dict[str, Any]) -> int:
    return int(_to_float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0))))


def _attendance_score(days: int, full_score: float) -> float:
    scale = full_score / 100.0
    if days > 50:
        return 0.0
    if days >= 21:
        return _round(90.0 * scale)
    return _round((100.0 - days * 0.5) * scale)


def _school_violence(row: Dict[str, Any], attendance: Dict[str, Any]) -> Tuple[float, bool]:
    measure = int(_to_float(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0))))
    total_full = 1000.0 if _track(row) == "실기일반" else 500.0
    if measure >= 9:
        return total_full, True
    rates = {1: 0.02, 2: 0.04, 3: 0.04, 4: 0.07, 5: 0.07, 6: 0.10, 7: 0.15, 8: 0.20}
    return total_full * rates.get(measure, 0.0), False


def calc_daegu_catholic_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    track = _track(row)
    if track not in STUDENT_RECORD_FULL:
        return result_cls("daegu_catholic_unknown_track", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [], ["지원하지 않는 전형명"])

    selected = _subject_rows(row, transcript, normalize_category)
    if not selected:
        return result_cls("daegu_catholic_transcript_detail_unavailable", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, selected, FORMULA_KEY, [], ["공식 반영교과 대상 과목을 산출할 수 없음"])

    avg_point = sum(item["point"] for item in selected) / len(selected)
    avg_grade = sum(item["converted_grade"] for item in selected) / len(selected)
    all_regular_nine = _all_regular_rank_grades_are_nine(selected)
    if all_regular_nine:
        course_score = 0.0
    else:
        course_score = _round(avg_point * COURSE_MULTIPLIER[track] + _course_bonus(track, transcript, attendance, normalize_category))
    days = _attendance_days(attendance)
    attendance_score = _attendance_score(days, ATTENDANCE_FULL[track])
    practical_full = PRACTICAL_FULL.get(track, 0.0)
    practical_score = _to_float(attendance.get("practical_score"), practical_full)
    deduction, disqualified = _school_violence(row, attendance)
    record_score = _round(course_score + attendance_score)
    total = _round(record_score + practical_score - deduction)

    selected.append({"category": "교과", "subject": f"반영 {len(selected)}과목 평균 환산점수", "point": avg_point})
    if all_regular_nine:
        selected.append({"category": "교과", "subject": "공통/일반선택 전 학년 석차등급 9등급 공식 0점 처리", "point": 0.0})
    selected.append({"category": "출결", "subject": f"미인정 결석 {days}일", "point": attendance_score})
    if deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 총점 감점", "point": -deduction})

    evidence = [
        f"대구가톨릭대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.56: 학생부 요소별 반영비율 교과성적 80%, 출석성적 20%",
        "p.56: 생활체육학과는 국/수/영/사/한국사/과학 상위 8과목, 진로선택 최대 2과목 포함",
        "p.56: 생활체육학과 외 전 모집단위는 공통/일반 상위 8과목 + 진로선택 상위 4과목",
        "p.57: 등급 환산점수 100/99.2/97.8/95.4/92/88/84.6/82.2/80, 전형유형별 승수 적용",
        "p.57: 공통/일반선택과목 전 학년 석차등급이 9등급이면 학생부 반영비율과 관계없이 0점",
        "p.59: 학생부교과/농어촌/기회균형 승수 4, 실기일반(디자인대학 제외) 승수 1.6",
        "p.59: 실기일반 생활체육학과/체육교육과 학생부 20% + 실기 80%, 총점 1,000점",
        "p.60: 출석은 미인정 결석만 반영, 지각/조퇴/결과 미반영",
    ]
    warnings = ["학교폭력 9호는 부적격 처리 대상"] if disqualified else []
    return result_cls(
        "disqualified_school_violence" if disqualified else "ready",
        UNIVERSITY,
        row.get("department", ""),
        track,
        record_score,
        STUDENT_RECORD_FULL[track],
        practical_full,
        total,
        _round(avg_grade),
        selected,
        FORMULA_KEY,
        evidence,
        warnings,
    )
