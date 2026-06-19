#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""청주대학교 2027 수시 공식요강 산식."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Callable, Dict, List, Tuple


FORMULA_KEY = "CHEONGJU_2027_OFFICIAL_RECORD_STANDARD_SCORE"
PDF_PATH = "source_files/pdfs_official/청주대학교/2027_청주대학교_수시모집요강.pdf"
PE_FORMULA_KEY = "CHEONGJU_2027_ART_SPORTS_RECORD300_PRACTICAL700"
ATHLETE_FORMULA_KEY = "CHEONGJU_2027_ATHLETE_RECORD300_INTERVIEW300_AWARD400"
INTERVIEW_FORMULA_KEY = "CHEONGJU_2027_RECORD700_INTERVIEW300"
RECORD_ONLY_FORMULA_KEY = "CHEONGJU_2027_RECORD1000"
CLUSTERS = {
    "국어": {"국어"},
    "영어": {"영어"},
    "수학": {"수학"},
    "탐구외국어": {"사회", "과학", "기타"},
}
ACHIEVEMENT_POINTS = {"수": 3.75, "우": 2.75, "미": 2.25, "양": 1.25, "가": 0.25}
SCHOOL_VIOLENCE_NON_ATHLETE = {1: 30.0, 2: 30.0, 3: 60.0, 4: 60.0, 5: 60.0, 6: 120.0, 7: 120.0}
SCHOOL_VIOLENCE_ATHLETE = {1: 30.0, 2: 30.0, 3: 60.0}


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return json.loads(value or "{}")
    return {}


def _round(value: float, places: str = "0.0001") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _before_3_1(item: Any) -> bool:
    return (int(item.grade), int(item.semester)) <= (3, 1)


def _attr(item: Any, *names: str) -> Any:
    for name in names:
        value = getattr(item, name, None)
        if value is not None:
            return value
    return None


def _cluster(item: Any, normalize_category: Callable[[str], str]) -> str | None:
    category = normalize_category(str(getattr(item, "category", "") or ""))
    for cluster, groups in CLUSTERS.items():
        if category in groups:
            return cluster
    return None


def _standard_point(item: Any) -> Tuple[float | None, str]:
    raw = _attr(item, "raw_score", "score")
    mean = _attr(item, "mean_score", "average_score", "subject_mean")
    std = _attr(item, "standard_deviation", "stddev", "std")
    if raw is not None and mean is not None and std is not None and float(std) != 0:
        point = 12.0 * ((float(raw) - float(mean)) / float(std)) + 75.0
        return max(0.0, min(100.0, _round(point))), "standard_score"

    percentile = _attr(item, "rank_percentile", "percentile")
    if percentile is not None:
        return _round(100.0 - float(percentile)), "rank_percentile"

    achievement = str(getattr(item, "achievement", "") or "").strip()
    if achievement in ACHIEVEMENT_POINTS:
        return ACHIEVEMENT_POINTS[achievement], "achievement_rating"

    return None, "unsupported_score_type"


def _candidate(item: Any, normalize_category: Callable[[str], str]) -> Dict[str, Any] | None:
    if not _before_3_1(item) or float(getattr(item, "credit", 1) or 0) < 2:
        return None
    cluster = _cluster(item, normalize_category)
    if cluster is None:
        return None
    if getattr(item, "rank_grade", None) is not None and not (1 <= int(item.rank_grade) <= 9):
        return None
    point, source = _standard_point(item)
    if point is None:
        return None
    return {
        "grade": item.grade,
        "semester": item.semester,
        "category": cluster,
        "subject": item.subject,
        "credit": float(getattr(item, "credit", 1) or 1),
        "converted_grade": getattr(item, "rank_grade", None),
        "point": point,
        "source": source,
    }


def _select_subjects(transcript: List[Any], normalize_category: Callable[[str], str]) -> List[Dict[str, Any]]:
    buckets: Dict[str, List[Dict[str, Any]]] = {key: [] for key in CLUSTERS}
    for item in transcript:
        candidate = _candidate(item, normalize_category)
        if candidate is not None:
            buckets[candidate["category"]].append(candidate)

    selected: List[Dict[str, Any]] = []
    for cluster in ["국어", "영어", "수학", "탐구외국어"]:
        selected.extend(sorted(buckets[cluster], key=lambda x: (-float(x["point"]), x["subject"]))[:2])
    return selected


def _blocked(row: Dict[str, Any], result_cls: Any, selected: List[Dict[str, Any]]) -> Any:
    return result_cls(
        "cheongju_transcript_detail_unavailable",
        "청주대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        None,
        None,
        None,
        None,
        None,
        selected,
        "CHEONGJU_2027_NEEDS_8_SUPPORTED_SUBJECTS",
        [
            "청주대학교 2027 수시모집요강 p.12: 반영교과 상위 8과목, 표준점수/석차백분율/평어 산식 사용",
        ],
        [f"지원 산식 입력을 갖춘 반영과목 {len(selected)}개: 8개 미만이면 추정 계산 금지"],
    )


def _course_score(selected: List[Dict[str, Any]], record_full: float) -> Tuple[float, str]:
    ratio = record_full / 1000.0
    source = selected[0]["source"]
    if any(item["source"] != source for item in selected):
        source = "mixed_supported_score"
    if source == "achievement_rating":
        avg = _round(sum(float(item["point"]) for item in selected) / 8.0)
        return _round(ratio * ((avg * 4.0 + 63.0) * 10.0), "0.000001"), source
    avg = _round(sum(float(item["point"]) for item in selected) / 8.0)
    return _round(ratio * avg * 10.0, "0.000001"), source


def _career_a_bonus(
    row: Dict[str, Any],
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> Tuple[float, List[Dict[str, Any]]]:
    if not _career_bonus_applies(row):
        return 0.0, []

    rows: List[Dict[str, Any]] = []
    for item in transcript:
        if not _before_3_1(item) or float(getattr(item, "credit", 1) or 0) < 2:
            continue
        if _cluster(item, normalize_category) is None:
            continue
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if achievement != "A":
            continue
        rows.append(
            {
                "grade": item.grade,
                "semester": item.semester,
                "category": "진로선택",
                "subject": str(getattr(item, "subject", "") or "성취도 A"),
                "point": 2.0,
                "source": "career_a_bonus",
            }
        )
    return _round(len(rows) * 2.0, "0.01"), rows


def _career_bonus_applies(row: Dict[str, Any]) -> bool:
    raw = _json_field(row, "raw_json") or row
    if raw.get("내신진로") != "O":
        return False
    if "이내" in str(row.get("quota", "") or raw.get("정원", "")):
        return False
    return row.get("department") == "스포츠재활학과"


def _attendance_days(attendance: Dict[str, Any]) -> int:
    return int(float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0))


def _athlete_attendance_score(days: int) -> float:
    if days <= 2:
        return 50.0
    if days <= 6:
        return 45.0
    if days <= 15:
        return 40.0
    if days <= 30:
        return 35.0
    return 30.0


def _school_violence(row: Dict[str, Any], attendance: Dict[str, Any]) -> Tuple[float, bool, List[Dict[str, Any]]]:
    measures_by_date: Dict[str, List[int]] = {}
    incidents = attendance.get("school_violence_incidents")
    if isinstance(incidents, list):
        for index, incident in enumerate(incidents):
            if not isinstance(incident, dict):
                continue
            measure = _measure_to_int(incident.get("measure", incident.get("호수")))
            if measure is None:
                continue
            date_key = str(incident.get("date") or incident.get("처분일") or f"incident-{index}")
            measures_by_date.setdefault(date_key, []).append(measure)
    else:
        raw = attendance.get("school_violence_measures")
        if raw in (None, ""):
            raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
        values = raw if isinstance(raw, list) else [raw]
        for index, value in enumerate(values):
            measure = _measure_to_int(value)
            if measure is not None:
                measures_by_date[f"measure-{index}"] = [measure]

    if not measures_by_date:
        return 0.0, False, []

    is_athlete = row.get("admission_track") == "특기자"
    deduction_table = SCHOOL_VIOLENCE_ATHLETE if is_athlete else SCHOOL_VIOLENCE_NON_ATHLETE
    ineligible_from = 4 if is_athlete else 8
    total = 0.0
    rows: List[Dict[str, Any]] = []
    ineligible = False
    for date_key, measures in measures_by_date.items():
        measure = max(measures)
        if measure >= ineligible_from:
            ineligible = True
            rows.append({"category": "학교폭력", "subject": f"{date_key} {measure}호 부적격", "point": None})
            continue
        deduction = deduction_table.get(measure, 0.0)
        total += deduction
        rows.append({"category": "학교폭력", "subject": f"{date_key} {measure}호 감점", "point": -deduction})
    return _round(total, "0.01"), ineligible, rows


def _measure_to_int(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _track_config(row: Dict[str, Any]) -> Tuple[float, float, str]:
    track = row.get("admission_track", "")
    if track == "예체능":
        return 300.0, 700.0, PE_FORMULA_KEY
    if track == "특기자":
        return 250.0, 700.0, ATHLETE_FORMULA_KEY
    if _is_interview_track(row):
        return 700.0, 300.0, INTERVIEW_FORMULA_KEY
    return 1000.0, 0.0, RECORD_ONLY_FORMULA_KEY


def _is_interview_track(row: Dict[str, Any]) -> bool:
    track = row.get("admission_track", "")
    return track in {"교과면접전형", "창의면접"}


def calc_cheongju_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    record_full, other_full, formula_key = _track_config(row)
    selected = _select_subjects(transcript, normalize_category)
    if len(selected) < 8:
        return _blocked(row, result_cls, selected)

    course, source = _course_score(selected, record_full)
    career_bonus, career_bonus_rows = _career_a_bonus(row, transcript, normalize_category)
    record_score = course + career_bonus
    other_score = 0.0
    track = row.get("admission_track", "")

    if track == "특기자":
        days = _attendance_days(attendance)
        att = _athlete_attendance_score(days)
        record_score += att
        other_score = float(attendance.get("interview_score", 300.0)) + float(attendance.get("award_score", attendance.get("competition_score", 400.0)))
        selected.append({"category": "출결", "subject": f"무단(사고) 결석 {days}일", "point": att})
    elif track == "예체능":
        if attendance.get("practical_absent"):
            return result_cls(
                "cheongju_practical_absent_ineligible",
                "청주대학교",
                row.get("department", ""),
                row.get("admission_track", ""),
                _round(record_score, "0.000001"),
                record_full,
                other_full,
                None,
                None,
                selected,
                formula_key,
                _evidence(),
                ["실기고사 미응시자는 입학사정 대상에서 제외(불합격 처리)"],
            )
        practical = _json_field(row, "practical_events_json")
        pass_count = attendance.get("pass_events", attendance.get("passed_practical_events"))
        if pass_count is not None:
            other_score = float(pass_count) * float(practical.get("first_deduction") or 175)
        else:
            other_score = float(attendance.get("practical_score", practical.get("practical_full_score") or 700))
    elif _is_interview_track(row):
        other_score = float(attendance.get("interview_score", 300.0))

    if career_bonus:
        selected.append({"category": "진로선택", "subject": "진로선택 A 가산점", "point": career_bonus})
        selected.extend(career_bonus_rows)

    violence_deduction, violence_ineligible, violence_rows = _school_violence(row, attendance)
    selected.extend(violence_rows)
    if violence_ineligible:
        return result_cls(
            "cheongju_school_violence_ineligible",
            "청주대학교",
            row.get("department", ""),
            row.get("admission_track", ""),
            _round(record_score, "0.000001"),
            record_full + (50.0 if track == "특기자" else 0.0),
            other_full,
            None,
            None,
            selected,
            formula_key,
            _evidence(),
            ["학교폭력 조치사항 부적격 처리 대상"],
        )
    total = _round(min(1000.0, max(0.0, record_score + other_score - violence_deduction)), "0.01")
    selected.append({"category": "교과", "subject": f"{source} 교과 환산", "point": course})
    evidence = _evidence()
    return result_cls(
        "ready",
        "청주대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        _round(record_score, "0.000001"),
        record_full + (50.0 if track == "특기자" else 0.0),
        other_full,
        total,
        None,
        selected,
        formula_key,
        evidence,
        [],
    )


def _evidence() -> List[str]:
    return [
        f"청주대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.12: 국어/영어/수학 각 상위 2과목, 사회/과학/제2외국어/한문 상위 2과목, 총 8과목 반영",
        "p.12: 표준점수 산식, 석차백분율 산식, 평어 환산점수 산식 확인",
        "p.12: 진로선택 A 가산점은 보건의료과학대학 정원내 전형에 한함",
        "p.13: 학교폭력 조치사항은 총점 1,000점에서 감점/부적격, 다른 날짜 처분은 누적, 동일 날짜는 최고 호수만 반영",
        "p.17: 교과면접전형 전체 모집단위 학생부교과70 + 면접30",
        "p.19: 지역인재전형 학생부교과100",
        "p.20: 예체능전형 생활체육학과 학생부교과30 + 실기70",
        "p.24: 생활체육학과 실기 총 700점, 175 x PASS 종목수",
        "p.24: 예체능전형 실기고사 미응시자는 입학사정 대상 제외, 생활체육학과 종목 미응시/전부 파울은 해당 종목 0점",
        "p.25: 특기자 생활체육학과 학생부30(교과25+출결5)+면접30+입상실적40",
        "p.25: 특기자 출결 50/45/40/35/30점, 무단(사고) 결석만 반영",
    ]
