#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""부산외국어대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, Iterable, List, Tuple


UNIVERSITY = "부산외국어대학교"
PDF_PATH = "source_files/pdfs_official/부산외국어대학교/2027_부산외국어대학교_수시모집요강.pdf"
FORMULA_KEY = "BUFS_2027_OFFICIAL_COURSE_INTERVIEW_PRACTICAL"
NON_CALC_KEY = "BUFS_2027_STUDENT_DOCUMENT_NON_CALCULATION"
GRADE_POINTS = {1: 100.0, 2: 99.0, 3: 98.0, 4: 97.0, 5: 96.0, 6: 95.0, 7: 94.0, 8: 93.0, 9: 70.0}
REQUIRED_GROUPS = {"국어", "영어", "수학"}
ELECTIVE_GROUPS = {"국어", "영어", "한국사", "수학", "사회", "과학", "제2외국어"}
CAREER_GRADES = {"A": 1, "B": 3, "C": 5}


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


def _before_3_1(item: Any) -> bool:
    return (_to_int(getattr(item, "grade", 0)), _to_int(getattr(item, "semester", 0))) <= (3, 1)


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    subject = str(getattr(item, "subject", "") or "")
    joined = f"{raw} {subject}"
    if "전문" in joined:
        return "기타"
    if "제2외국어" in joined:
        return "제2외국어"
    normalized = normalize_category(raw)
    if normalized in ELECTIVE_GROUPS:
        return normalized
    return "기타"


def _converted_grade(item: Any) -> Tuple[int, str] | None:
    rank = getattr(item, "rank_grade", None)
    if rank not in (None, ""):
        grade = _to_int(rank, -1)
        return (grade, "rank_grade") if grade in GRADE_POINTS else None
    achievement = str(getattr(item, "achievement", "") or "").strip().upper()
    if achievement in CAREER_GRADES:
        return CAREER_GRADES[achievement], "career_achievement"
    return None


def _candidate(item: Any, normalize_category: Callable[[str], str]) -> Dict[str, Any] | None:
    if not _before_3_1(item):
        return None
    converted = _converted_grade(item)
    if converted is None:
        return None
    grade, source = converted
    group = _group(item, normalize_category)
    if group not in ELECTIVE_GROUPS:
        return None
    return {
        "grade": _to_int(getattr(item, "grade", 0)),
        "semester": _to_int(getattr(item, "semester", 0)),
        "category": group,
        "subject": str(getattr(item, "subject", "") or ""),
        "credit": _to_float(getattr(item, "credit", 1), 1.0),
        "converted_grade": grade,
        "point": GRADE_POINTS[grade],
        "source": source,
    }


def _filler(index: int, bucket: str) -> Dict[str, Any]:
    return {
        "grade": None,
        "semester": None,
        "category": bucket,
        "subject": f"부족 반영과목 {index}",
        "credit": 0.0,
        "converted_grade": 9,
        "point": GRADE_POINTS[9],
        "source": "official_missing_subject_filled_as_grade_9",
    }


def _sort_key(row: Dict[str, Any]) -> Tuple[float, int, str]:
    career_penalty = 1 if row["source"] == "career_achievement" else 0
    return (-float(row["point"]), career_penalty, str(row["subject"]))


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    candidates = [row for item in transcript if (row := _candidate(item, normalize_category))]
    candidates.sort(key=_sort_key)
    selected: List[Dict[str, Any]] = []
    used: set[int] = set()
    career_count = 0

    def can_use(row: Dict[str, Any]) -> bool:
        return row["source"] != "career_achievement" or career_count < 2

    for idx, row in enumerate(candidates):
        if row["category"] in REQUIRED_GROUPS and can_use(row):
            selected.append(row)
            used.add(idx)
            career_count += 1 if row["source"] == "career_achievement" else 0
            if len(selected) == 3:
                break
    while len(selected) < 3:
        selected.append(_filler(len(selected) + 1, "필수지정교과"))

    for idx, row in enumerate(candidates):
        if idx in used or not can_use(row):
            continue
        selected.append(row)
        used.add(idx)
        career_count += 1 if row["source"] == "career_achievement" else 0
        if len(selected) == 10:
            break
    while len(selected) < 10:
        selected.append(_filler(len(selected) + 1, "선택교과"))
    return selected


def _other_score(attendance: Dict[str, Any], keys: Iterable[str], full_score: float) -> float:
    for key in keys:
        if attendance.get(key) not in (None, ""):
            return min(full_score, max(0.0, _to_float(attendance.get(key))))
    event_scores = attendance.get("practical_event_scores")
    if isinstance(event_scores, list):
        return min(full_score, max(0.0, sum(_to_float(score) for score in event_scores)))
    return full_score


def _violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get("school_violence_measures", attendance.get("school_violence_measure", attendance.get("학교폭력조치", "")))
    if isinstance(raw, list):
        return [_to_int(value) for value in raw if _to_int(value) > 0]
    if isinstance(raw, str) and "," in raw:
        return [_to_int(value) for value in raw.split(",") if _to_int(value) > 0]
    measure = _to_int(raw)
    return [measure] if measure > 0 else []


def _violence_deduction(attendance: Dict[str, Any]) -> float:
    table = {1: 10.0, 2: 10.0, 3: 10.0, 4: 20.0, 5: 20.0, 6: 20.0, 7: 20.0, 8: 40.0, 9: 80.0}
    return sum(table.get(measure, 0.0) for measure in _violence_measures(attendance))


def _non_calculation(row: Dict[str, Any], result_cls: Any) -> Any:
    evidence = [
        f"부산외국어대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.17-p.18: 학생부서류전형은 학교생활기록부 100% 정성적·종합평가",
        "p.18: 학교생활기록부 내 교과 성적은 정량평가가 아닌 정성평가 요소로 반영",
    ]
    return result_cls("non_calculation_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], NON_CALC_KEY, evidence, [])


def _track_config(row: Dict[str, Any]) -> Tuple[float, float, str]:
    track = str(row.get("admission_track", "") or "")
    if track == "체육실기우수자":
        return 400.0, 600.0, "실기"
    if track == "교과면접":
        return 700.0, 300.0, "면접"
    return 0.0, 0.0, "unsupported"


def calc_bufs_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any, normalize_category: Callable[[str], str]) -> Any:
    if row.get("admission_track") == "학생부서류":
        return _non_calculation(row, result_cls)
    course_full, other_full, mode = _track_config(row)
    if mode == "unsupported":
        return result_cls("bufs_unknown_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], FORMULA_KEY, [], ["지원하지 않는 전형명"])

    selected = _select_subjects(transcript, normalize_category)
    grade_sum = sum(float(item["point"]) for item in selected)
    course_score = _round(grade_sum * course_full / 1000.0)
    keys = ("practical_score", "practical_raw_score") if mode == "실기" else ("interview_score",)
    other_score = _other_score(attendance, keys, other_full)
    deduction = _violence_deduction(attendance)
    total = _round(max(0.0, course_score + other_score - deduction))

    selected_summary = list(selected)
    selected_summary.append({"category": "교과", "subject": f"교과 10과목 합 {grade_sum:g}점 x {course_full / 1000:g}", "point": course_score})
    selected_summary.append({"category": mode, "subject": f"{mode} {other_full:g}점", "point": other_score})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "조치사항 누적 총점 감점", "point": -deduction})
    reflected_grade = _round(sum(float(item["converted_grade"]) for item in selected) / len(selected), "0.000001")
    evidence = [
        f"부산외국어대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.15: 교과면접전형 학생부교과 700점(70%) + 면접 300점(30%)",
        "p.40: 체육실기우수자전형 학생부교과 400점(40%) + 실기 600점(60%)",
        "p.44: 국어·영어·수학 필수 3과목, 전체 반영교과 선택 7과목, 진로선택 최대 2과목",
        "p.44: 등급별 과목점수 1=100,2=99,3=98,4=97,5=96,6=95,7=94,8=93,9=70",
        "p.46: 출결상황 배점표는 체육경기실적우수자전형만 적용",
        "p.46: 학교폭력 그 외 모든 전형 1~3호 10점, 4~7호 20점, 8호 40점, 9호 80점 감점; 복수 조치사항 누적 감점",
        "p.46: 전형별 학생부 총점 산출방법, 체육실기우수자 교과 40%, 교과면접 교과 70%",
        "p.51: 체육실기우수자 실기 선택 3종목, 종목별 200점",
    ]
    warnings: List[str] = []
    if mode == "면접":
        warnings.append("practical_full_score 필드는 기존 결과 구조상 면접 300점 만점을 저장")
    return result_cls("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), course_score, course_full, other_full, total, reflected_grade, selected_summary, FORMULA_KEY, evidence, warnings)
