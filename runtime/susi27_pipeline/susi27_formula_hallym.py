from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "한림대학교"
PDF_PATH = "source_files/pdfs_official/한림대학교/2027_한림대학교_수시모집요강.pdf"
FORMULA_KEY = "HALLYM_2027_OFFICIAL_COURSE900_ATTENDANCE100"
NON_CALC_KEY = "HALLYM_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"
COURSE_TRACKS = {"교과우수", "지역인재", "한림케어1", "농어촌"}
CAREER_POINTS = {"A": 10.0, "B": 8.0, "C": 4.0}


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


def _before_3_1(subject: SubjectRecord) -> bool:
    return (_to_int(subject.grade), _to_int(subject.semester)) <= (3, 1)


def _group(subject: SubjectRecord) -> str:
    category = str(subject.category or "")
    normalized = normalize_category(category)
    if normalized == "한국사":
        return "기타"
    if "역사" in category or "도덕" in category:
        return "사회"
    return normalized


def _regular_rows(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        group = _group(subject)
        rank_grade = _to_int(subject.rank_grade, -1)
        if not _before_3_1(subject) or group not in {"국어", "영어", "수학", "사회", "과학"}:
            continue
        if rank_grade < 1 or rank_grade > 9:
            continue
        rows.append({
            "index": index,
            "grade": _to_int(subject.grade),
            "semester": _to_int(subject.semester),
            "category": group,
            "subject": str(subject.subject or ""),
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": rank_grade,
            "source": "rank_grade",
        })
    return rows


def _group_average(rows: List[Dict[str, Any]]) -> float:
    credits = sum(_to_float(row.get("credit"), 0.0) for row in rows)
    if credits <= 0:
        return 0.0
    weighted = sum(_to_float(row.get("converted_grade")) * _to_float(row.get("credit"), 0.0) for row in rows)
    return weighted / credits


def _selected_groups(transcript: List[SubjectRecord]) -> Tuple[List[Dict[str, Any]], float]:
    rows = _regular_rows(transcript)
    groups: List[Dict[str, Any]] = []
    for group in ["국어", "영어", "수학", "사회", "과학"]:
        group_rows = [row for row in rows if row["category"] == group]
        if group_rows:
            avg = _group_average(group_rows)
            groups.append({"category": group, "subject": f"{group} 교과 평균", "converted_grade": _round(avg, "0.00001"), "rows": group_rows})
    if not groups:
        return [], 0.0

    social_science = [group for group in groups if group["category"] in {"사회", "과학"}]
    if social_science:
        selected_social_science = min(social_science, key=lambda item: item["converted_grade"])
        groups = [group for group in groups if group["category"] not in {"사회", "과학"}]
        groups.append(selected_social_science)

    selected = sorted(groups, key=lambda item: (item["converted_grade"], item["category"]))[:3]
    if len(selected) < 3:
        return selected, 0.0
    avg_grade = sum(_to_float(item["converted_grade"]) for item in selected) / 3.0
    return selected, avg_grade


def _career_bonus(transcript: List[SubjectRecord]) -> float:
    scores: List[float] = []
    for subject in transcript:
        if not _before_3_1(subject):
            continue
        achievement = str(subject.achievement or "").strip().upper()
        if achievement in CAREER_POINTS:
            scores.append(CAREER_POINTS[achievement])
    scores.sort(reverse=True)
    if not scores:
        return 0.0
    while len(scores) < 3:
        scores.append(0.0)
    return _round(sum(scores[:3]) / 3.0)


def _attendance_days(attendance: Dict[str, Any]) -> int:
    absent = _to_float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)))
    late = _to_float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)))
    early = _to_float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)))
    result = _to_float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)))
    return int(absent + int((late + early + result) // 3))


def _attendance_score(attendance: Dict[str, Any]) -> Tuple[float, int]:
    days = _attendance_days(attendance)
    if days <= 2:
        return 100.0, days
    if days <= 5:
        return 87.5, days
    if days <= 8:
        return 75.0, days
    if days <= 12:
        return 62.5, days
    if days <= 16:
        return 50.0, days
    if days <= 20:
        return 37.5, days
    if days <= 25:
        return 25.0, days
    if days <= 30:
        return 12.5, days
    return 0.0, days


def _violence_deduction(attendance: Dict[str, Any]) -> Tuple[float, bool]:
    measure = _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))
    if measure <= 3:
        return 0.0, False
    if measure <= 5:
        return 50.0, False
    if measure <= 7:
        return 70.0, False
    if measure == 8:
        return 100.0, False
    return 0.0, True


def _non_calculation(row: Dict[str, Any]) -> FormulaResult:
    evidence = [
        f"한림대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.26/p.83-p.89: 학교생활우수자전형은 서류평가 및 면접평가 정성평가 전형",
    ]
    return FormulaResult("non_calculation_track", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], NON_CALC_KEY, evidence, ["학생부종합 학교생활우수자전형은 정량 교과점수 자동 산출 대상이 아님"])


def calc_hallym_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    track = str(row.get("admission_track", "") or "")
    if track == "학교생활":
        return _non_calculation(row)
    if track not in COURSE_TRACKS:
        return FormulaResult("missing_plugin", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [PDF_PATH], ["지원하지 않는 전형명"])

    selected, avg_grade = _selected_groups(transcript)
    if avg_grade <= 0:
        return FormulaResult("missing_plugin", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, selected, FORMULA_KEY, [PDF_PATH], ["반영 가능한 교과군이 3개 미만"])

    regular_score = 1012.5 - (112.5 * avg_grade)
    career_bonus = _career_bonus(transcript)
    course_score = min(900.0, max(0.0, regular_score + career_bonus))
    attendance_score, days = _attendance_score(attendance)
    deduction, excluded = _violence_deduction(attendance)
    if excluded:
        return FormulaResult("excluded_by_school_violence", UNIVERSITY, row.get("department", ""), track, None, 1000.0, 0.0, None, _round(avg_grade), selected, FORMULA_KEY, [PDF_PATH], ["학교폭력 조치 9호는 불합격(사정제외)"])

    record_score = _round(course_score + attendance_score)
    total = _round(record_score - deduction)
    selected_summary = list(selected)
    selected_summary.extend([
        {"category": "일반교과", "subject": f"평균석차등급 {avg_grade:.5f}", "point": _round(regular_score)},
        {"category": "진로선택", "subject": "상위 3과목 성취도 가산점", "point": career_bonus},
        {"category": "출결", "subject": f"미인정 결석환산 {days}일", "point": attendance_score},
    ])
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "일반학과 학생부교과 전형총점 감점", "point": -deduction})

    evidence = [
        f"한림대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "입학처 공지 2026-05-28: 2027학년도 신입학 수시모집요강 첨부 PDF SHA256 f6e42765ddae2a2c3e5cb696a0da82d5bea0b8ef68a73e46189d82a838b969f7",
        "p.38: 학생부교과 일괄합산 교과 900점 + 출결 100점, 진로선택 상위 3과목 최대 10점 가산",
        "p.77-p.78: 1-1~3-1, 학년별 가중치 없음, 국어·영어·수학·사회/과학 중 상위 3개 교과 평균",
        "p.78: 학생부교과 일반교과 산식 1,012.5 - [112.5 × 평균석차등급], 진로선택 A=10/B=8/C=4",
        "p.80-p.82: 성적 산출 예시에서 국어·수학·과학 3개 교과 평균석차등급 2.51889 사용",
        "p.80: 출결은 미인정 결석·지각·조퇴·결과만 반영, 지각·조퇴·결과 3회=결석 1회",
        "p.90: 일반학과 학생부교과 학교폭력 4~5호 50점, 6~7호 70점, 8호 100점, 9호 불합격",
    ]
    return FormulaResult("ready", UNIVERSITY, row.get("department", ""), track, record_score, 1000.0, 0.0, total, _round(avg_grade), selected_summary, FORMULA_KEY, evidence, [])
