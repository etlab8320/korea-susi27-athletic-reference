from __future__ import annotations

from typing import Any, Dict, List, Tuple


CONVERSION_POINTS = {
    1: 1.0,
    2: 0.875,
    3: 0.8125,
    4: 0.75,
    5: 0.6875,
    6: 0.625,
    7: 0.5,
    8: 0.25,
    9: 0.0,
}
CAREER_POINTS = {"A": 1.0, "B": 0.875, "C": 0.8125}
CAREER_GRADES = {"A": 1, "B": 2, "C": 3}


def calc_gyeongguk_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    formula_result: Any,
    missing_plugin_result: Any,
    normalize_category: Any,
) -> Any:
    """경국대 2027 수시모집요강 공식 확인본."""
    selected = _select_subjects(transcript, normalize_category)
    if not selected:
        return missing_plugin_result(row, "gyeongguk_no_selectable_subjects")

    credit_sum = sum(float(item["credit"]) for item in selected)
    a_value = sum(float(item["conversion_point"]) * float(item["credit"]) for item in selected) / credit_sum
    course_score = round(224.0 + 96.0 * a_value, 6)
    attendance_score, absence_days = _attendance_score_80(attendance)
    record_score = round(course_score + attendance_score, 6)

    selected.append({
        "category": "출결",
        "subject": f"미인정 결석환산 {absence_days}일",
        "credit": 0,
        "converted_grade": 0,
        "conversion_point": attendance_score,
        "source": "gyeongguk_attendance_80_table",
    })

    evidence = [
        "경국대학교 2027 수시모집요강 lines 5174-5182: 체육학전공 실기 60% + 학생부 40%(학생부: 교과 80 + 출결 20)",
        "lines 5224-5264: 체육학전공 학생부 교과 기본 224 + 실질 96, 출결 기본 56 + 실질 24, 실기 420 + 180",
        "lines 7935-7968: 공통/일반 국수영 상위 7과목 + 사회/과학/한국사 상위 2과목, 진로선택 모든 과목 상위 3과목",
        "lines 8316-8493: 석차등급 환산점수 및 교과성적 = 기본점수 + 실질반영점수 x A값",
        "lines 8722-8830: 출결 80점 표, 미인정 지각/조퇴/결과 3회는 결석 1일",
    ]
    avg_grade = round(
        sum(int(item["converted_grade"]) * float(item["credit"]) for item in selected if float(item["credit"]) > 0) / credit_sum,
        6,
    )
    return formula_result(
        "ready",
        "경국대학교",
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        400.0,
        600.0,
        round(record_score + 600.0, 6),
        avg_grade,
        selected,
        "GYEONGGUK_2027_PRACTICAL_COURSE320_ATTENDANCE80_PRACTICAL600",
        evidence,
        [],
    )


def _select_subjects(transcript: List[Any], normalize_category: Any) -> List[Dict[str, Any]]:
    core: List[Dict[str, Any]] = []
    explore: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for item in transcript:
        if (int(item.grade), int(item.semester)) > (3, 1):
            continue
        group = normalize_category(item.category)
        if item.rank_grade is not None:
            candidate = _regular_candidate(item, group)
            if candidate is None:
                continue
            if group in {"국어", "수학", "영어"}:
                core.append(candidate)
            elif group in {"사회", "과학", "한국사"}:
                explore.append(candidate)
            continue
        candidate = _career_candidate(item, group)
        if candidate is not None:
            career.append(candidate)

    key = lambda x: (float(x["conversion_point"]), -int(x["converted_grade"]), float(x["credit"]), str(x["subject"]))
    return (
        sorted(core, key=key, reverse=True)[:7]
        + sorted(explore, key=key, reverse=True)[:2]
        + sorted(career, key=key, reverse=True)[:3]
    )


def _regular_candidate(item: Any, group: str) -> Dict[str, Any] | None:
    grade = int(item.rank_grade)
    if grade not in CONVERSION_POINTS:
        return None
    return _candidate(item, group, grade, CONVERSION_POINTS[grade], "rank_grade")


def _career_candidate(item: Any, group: str) -> Dict[str, Any] | None:
    achievement = str(item.achievement or "").strip().upper()
    if achievement not in CAREER_POINTS:
        return None
    return _candidate(item, group, CAREER_GRADES[achievement], CAREER_POINTS[achievement], "career_achievement")


def _candidate(item: Any, group: str, grade: int, point: float, source: str) -> Dict[str, Any]:
    return {
        "grade": item.grade,
        "semester": item.semester,
        "category": group,
        "subject": item.subject,
        "credit": float(item.credit),
        "converted_grade": grade,
        "conversion_point": point,
        "source": source,
    }


def _attendance_score_80(attendance: Dict[str, Any]) -> Tuple[float, int]:
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0)
    late = float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)) or 0)
    early = float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)) or 0)
    result = float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)) or 0)
    days = int(absent + int((late + early + result) // 3))
    if days <= 2:
        return 80.0, days
    if days <= 4:
        return 77.0, days
    if days <= 6:
        return 74.0, days
    if days <= 9:
        return 71.0, days
    if days <= 12:
        return 68.0, days
    if days <= 16:
        return 65.0, days
    if days <= 20:
        return 62.0, days
    if days <= 25:
        return 59.0, days
    return 56.0, days
