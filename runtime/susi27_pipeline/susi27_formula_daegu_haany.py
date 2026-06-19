from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "대구한의대학교"
PDF_PATH = "source_files/pdfs_official/대구한의대학교/2027_대구한의대학교_수시모집요강.pdf"
FORMULA_KEY = "DAEGU_HAANY_2027_TOP9_REGULAR_CAREER3_OFFICIAL"
REGULAR_GROUPS = {"국어", "수학", "영어", "사회", "과학", "한국사"}
CAREER_GROUPS = {"국어", "수학", "영어", "사회", "과학"}
GRADE_POINTS = {1: 100.0, 2: 99.0, 3: 95.0, 4: 90.0, 5: 85.0, 6: 80.0, 7: 70.0, 8: 50.0, 9: 10.0}
CAREER_GRADES = {"A": 1, "B": 2, "C": 3}
ATTENDANCE_TABLE = [
    (0, 1, 150.0),
    (2, 3, 149.0),
    (4, 5, 148.0),
    (6, 7, 146.0),
    (8, 9, 144.0),
    (10, 11, 142.0),
    (12, 13, 140.0),
    (14, 15, 138.0),
    (16, 999, 135.0),
]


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


def _track(row: Dict[str, Any]) -> str:
    return str(row.get("admission_track", "") or "")


def _within_semester(subject: SubjectRecord) -> bool:
    grade = _to_int(subject.grade)
    semester = _to_int(subject.semester)
    return 1 <= grade <= 3 and semester in {1, 2} and not (grade == 3 and semester > 1)


def _is_career(subject: SubjectRecord) -> bool:
    course_type = str(getattr(subject, "course_type", "") or "")
    achievement = str(subject.achievement or "").strip().upper()
    return "진로" in course_type or (subject.rank_grade is None and achievement in CAREER_GRADES)


def _regular_row(subject: SubjectRecord, index: int) -> Dict[str, Any] | None:
    group = normalize_category(str(subject.category or ""))
    grade = _to_int(subject.rank_grade, -1)
    if group not in REGULAR_GROUPS or grade not in GRADE_POINTS:
        return None
    return {
        "index": index,
        "grade": _to_int(subject.grade),
        "semester": _to_int(subject.semester),
        "category": group,
        "subject": str(subject.subject or ""),
        "credit": _to_float(subject.credit, 1.0),
        "converted_grade": grade,
        "point": GRADE_POINTS[grade],
        "source": "regular",
    }


def _career_row(subject: SubjectRecord, index: int) -> Dict[str, Any] | None:
    group = normalize_category(str(subject.category or ""))
    achievement = str(subject.achievement or "").strip().upper()
    grade = CAREER_GRADES.get(achievement)
    if group not in CAREER_GROUPS or grade is None:
        return None
    return {
        "index": index,
        "grade": _to_int(subject.grade),
        "semester": _to_int(subject.semester),
        "category": group,
        "subject": str(subject.subject or ""),
        "credit": 2.0,
        "converted_grade": grade,
        "point": GRADE_POINTS[grade],
        "achievement": achievement,
        "source": "career",
    }


def _selected_subjects(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_semester(subject):
            continue
        if _is_career(subject):
            row = _career_row(subject, index)
            if row is not None:
                career.append(row)
            continue
        row = _regular_row(subject, index)
        if row is not None:
            regular.append(row)

    regular.sort(key=lambda item: (item["converted_grade"], item["credit"], item["index"]))
    career.sort(key=lambda item: (item["converted_grade"], item["index"]))
    selected_career = career[:3]
    regular_limit = 12 - len(selected_career) if len(selected_career) < 3 else 9
    return regular[:regular_limit] + selected_career


def _course_score(transcript: List[SubjectRecord]) -> Tuple[float, float, List[Dict[str, Any]]]:
    selected = _selected_subjects(transcript)
    credit_sum = sum(_to_float(item["credit"]) for item in selected)
    if not selected or credit_sum <= 0:
        return 0.0, 9.0, []
    point_avg = sum(_to_float(item["point"]) * _to_float(item["credit"]) for item in selected) / credit_sum
    grade_avg = sum(_to_float(item["converted_grade"]) * _to_float(item["credit"]) for item in selected) / credit_sum
    return _round(900.0 + point_avg), _round(grade_avg, "0.001"), selected


def _attendance_days(attendance: Dict[str, Any]) -> int:
    for key in ("daegu_haany_grade12_absence_days", "grade12_unexcused_absence_days", "unexcused_absence_days", "미인정결석"):
        if attendance.get(key) not in (None, ""):
            return _to_int(attendance.get(key))
    return 0


def _attendance_score(attendance: Dict[str, Any]) -> Tuple[float, int]:
    days = _attendance_days(attendance)
    for start, end, score in ATTENDANCE_TABLE:
        if start <= days <= end:
            return score, days
    return 135.0, days


def _violence(attendance: Dict[str, Any]) -> Tuple[float, bool]:
    measure = _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))
    if measure >= 9:
        return 1000.0, True
    if measure >= 7:
        return 20.0, False
    if measure >= 4:
        return 10.0, False
    if measure >= 1:
        return 5.0, False
    return 0.0, False


def calc_daegu_haany_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    track = _track(row)
    course_1000, avg_grade, selected = _course_score(transcript)
    if not selected:
        return FormulaResult("daegu_haany_no_selected_subjects", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [PDF_PATH], ["공식 반영교과 대상 과목을 산출할 수 없음"])

    attendance_component = 0.0
    other_full = 0.0
    practical_full = 0.0
    if track == "실기일반":
        record_score = _round(course_1000 * 0.10)
        record_full = 100.0
        practical_full = 900.0
    elif track == "면접":
        attendance_component, days = _attendance_score(attendance)
        record_score = _round(course_1000 * 0.60 + attendance_component)
        record_full = 750.0
        other_full = 250.0
        selected = selected + [{"category": "출결", "subject": f"1,2학년 미인정 결석 {days}일", "credit": 0, "point": attendance_component}]
    elif track == "일반":
        record_score = course_1000
        record_full = 1000.0
    else:
        return FormulaResult("daegu_haany_unknown_track", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [PDF_PATH], ["지원하지 않는 전형명"])

    deduction, disqualified = _violence(attendance)
    total = _round(record_score + practical_full + other_full - deduction)
    if deduction:
        selected = selected + [{"category": "학교폭력", "subject": "학교폭력 조치사항 총점 감점", "credit": 0, "point": -deduction}]

    evidence = [
        f"대구한의대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.16: 전형요약 학생부교과 일반 100%, 면접전형 그 외 모집단위 교과 60% + 출결 15% + 면접 25%",
        "p.35: 실기/실적 일반전형 체육학과 학생부교과 10% + 실기 90%, 총점 1,000점",
        "p.35: 체육학과 실기 제자리멀리뛰기 200 + 60m Z자 달리기 200 + 메디신볼던지기 200 + 기본점수 300 = 900점",
        "p.44: 한의예과 제외 전 모집단위 국/수/영/사/과/한국사 교과 중 공통·일반 상위 9과목 + 진로선택 상위 3과목",
        "p.44: 진로선택 A=1등급, B=2등급, C=3등급, 진로선택 이수단위는 실제 단위와 무관하게 2로 반영",
        "p.44: 공통·일반 상위과목은 석차등급 우선, 동일 등급이면 이수단위가 적은 순으로 반영",
        "p.25: 면접전형 출결은 학생부 1,2학년 결석일수 합산, 질병 결석 제외, 0~1일 150점부터 16일 이상 135점",
        "p.9/p.24/p.35: 학교폭력 조치사항 1~3호 5점, 4~6호 10점, 7~8호 20점, 9호 부적격",
    ]
    warnings = ["학교폭력 9호는 부적격 처리 대상"] if disqualified else []
    return FormulaResult(
        "disqualified_school_violence" if disqualified else "ready",
        UNIVERSITY,
        row.get("department", ""),
        track,
        record_score,
        record_full,
        practical_full,
        total,
        avg_grade,
        selected,
        FORMULA_KEY,
        evidence,
        warnings,
    )
