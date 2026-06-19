from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "목원대학교"
PDF_PATH = "source_files/pdfs_official/목원대학교/2027_목원대학교_수시모집요강.pdf"
FORMULA_KEY = "MOKWON_2027_OFFICIAL_TOP5_CAREER3_DENOM785"
TRACK_FULL_SCORES = {
    "실기교과": (100.0, 900.0),
    "교과": (1000.0, 0.0),
    "지역인재": (1000.0, 0.0),
}
EDUCATION_PRACTICAL_DEPARTMENTS = {"음악교육과", "음악교육과(교직)", "미술교육과", "미술교육과(교직)"}
GRADE_POINTS = {1: 100.0, 2: 95.0, 3: 90.0, 4: 85.0, 5: 80.0, 6: 75.0, 7: 70.0, 8: 65.0, 9: 50.0}
CAREER_GRADES = {"A": 2, "B": 3, "C": 4}
DENOMINATOR = 785.0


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


def _is_graduate(attendance: Dict[str, Any]) -> bool:
    if attendance.get("is_graduate") not in (None, ""):
        return bool(attendance.get("is_graduate"))
    status = str(attendance.get("graduation_status", "") or "").lower()
    return status in {"graduate", "graduated", "졸업", "졸업자"}


def _within_limit(subject: SubjectRecord, attendance: Dict[str, Any]) -> bool:
    grade = _to_int(subject.grade)
    semester = _to_int(subject.semester)
    if grade not in {1, 2, 3} or semester not in {1, 2}:
        return False
    return not (grade == 3 and semester > (2 if _is_graduate(attendance) else 1))


def _is_reflected_category(subject: SubjectRecord) -> bool:
    return normalize_category(str(subject.category or "")) != "기타"


def _is_career_subject(subject: SubjectRecord) -> bool:
    explicit = str(getattr(subject, "course_type", "") or getattr(subject, "교과구분", "") or "")
    if "진로" in explicit:
        return True
    return subject.rank_grade in (None, "") and str(subject.achievement or "").strip().upper() in CAREER_GRADES


def _regular_candidates(transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        rank_grade = _to_int(subject.rank_grade, -1)
        if not _within_limit(subject, attendance) or not _is_reflected_category(subject) or _is_career_subject(subject):
            continue
        if 1 <= rank_grade <= 9:
            rows.append({
                "index": index,
                "grade": _to_int(subject.grade),
                "semester": _to_int(subject.semester),
                "category": normalize_category(str(subject.category or "")),
                "subject": str(subject.subject or ""),
                "credit": _to_float(subject.credit, 1.0),
                "converted_grade": rank_grade,
                "point": GRADE_POINTS[rank_grade],
                "source": "rank_grade",
            })
    return sorted(rows, key=lambda row: (row["converted_grade"], -row["credit"], row["index"]))[:5]


def _career_candidates(transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_limit(subject, attendance) or not _is_reflected_category(subject):
            continue
        if not _is_career_subject(subject):
            continue
        achievement = str(subject.achievement or "").strip().upper()
        has_rank_grade = subject.rank_grade not in (None, "")
        converted = 4 if has_rank_grade else CAREER_GRADES.get(achievement)
        if converted is None:
            continue
        rows.append({
            "index": index,
            "grade": _to_int(subject.grade),
            "semester": _to_int(subject.semester),
            "category": normalize_category(str(subject.category or "")),
            "subject": str(subject.subject or ""),
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": converted,
            "point": GRADE_POINTS[converted],
            "source": "career_achievement",
        })
    selected = sorted(rows, key=lambda row: (row["converted_grade"], -row["credit"], row["index"]))[:3]
    while len(selected) < 3:
        selected.append({
            "category": "진로선택 부족",
            "subject": f"진로선택 부족과목 {len(selected) + 1}",
            "credit": 1.0,
            "converted_grade": 4,
            "point": GRADE_POINTS[4],
            "source": "official_missing_career_c_grade",
        })
    return selected


def _selected_subjects(transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    regular = _regular_candidates(transcript, attendance)
    while len(regular) < 5:
        regular.append({
            "category": "일반과목 부족",
            "subject": f"일반과목 부족 {len(regular) + 1}",
            "credit": 1.0,
            "converted_grade": 9,
            "point": GRADE_POINTS[9],
            "source": "official_missing_regular_grade9",
        })
    return regular + _career_candidates(transcript, attendance)


def _record_score(selected: List[Dict[str, Any]], full_score: float) -> Tuple[float, float]:
    raw_sum = sum(_to_float(row.get("point"), 0.0) for row in selected)
    return _round(raw_sum * full_score / DENOMINATOR), raw_sum


def _practical_score(attendance: Dict[str, Any], full_score: float) -> float:
    if full_score <= 0:
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        return min(full_score, max(0.0, sum(_to_float(score) for score in scores)))
    return full_score


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    measure = _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))
    if measure in {4, 5}:
        return 10.0
    if measure in {6, 7}:
        return 25.0
    if measure in {8, 9}:
        return 50.0
    return 0.0


def calc_mokwon_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    track = str(row.get("admission_track", "") or "")
    record_full, practical_full = TRACK_FULL_SCORES.get(track, (None, None))
    department = str(row.get("department", "") or "")
    if track == "실기교과" and department in EDUCATION_PRACTICAL_DEPARTMENTS:
        record_full, practical_full = 400.0, 600.0
    if record_full is None:
        return FormulaResult("missing_plugin", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [PDF_PATH], ["지원하지 않는 전형명"])

    selected = _selected_subjects(transcript, attendance)
    record, raw_sum = _record_score(selected, record_full)
    practical = _practical_score(attendance, practical_full)
    deduction = _school_violence_deduction(attendance)
    total = _round(record + practical - deduction)
    avg_grade = _round(sum(_to_float(row["converted_grade"]) for row in selected) / len(selected), "0.001")
    selected_summary = list(selected)
    selected_summary.append({"category": "교과", "subject": f"교과환산점수 합 {raw_sum:.1f}/785", "point": record})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "전형총점 감점", "point": -deduction})
    return FormulaResult("ready", UNIVERSITY, row.get("department", ""), track, record, record_full, practical_full, total, avg_grade, selected_summary, FORMULA_KEY, _evidence(), [])


def _evidence() -> List[str]:
    return [
        f"목원대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "입학처 수시모집요강 직접 다운로드 SHA256 de6e393f1be606339d74602756c7b6c8b0a9533ff9f67e1d221ca304cbe179d1",
        "p.7: 스포츠건강관리학과 교과 20명, 지역인재 3명, 실기교과 28명, 특기자 9명",
        "p.14: 교과·지역인재 학생부(교과) 100%, 스포츠건강관리학과 실기교과 학생부(교과) 10% + 실기 90%",
        "p.14/p.22: 음악교육과·미술교육과 실기교과 학생부(교과) 40% + 실기 60%",
        "p.22: 스포츠건강관리학과 실기교과 학생부 최고100점 + 실기 최고900점",
        "p.22: 음악교육과·미술교육과 실기교과 학생부 최고400점 + 실기 최고600점",
        "p.23: 스포츠건강관리학과 실기 10m왕복달리기 450점 + 제자리멀리뛰기 450점",
        "p.38: 학년 구분 없이 상위 5과목과 진로선택 상위 3과목 총 8개, 전학년 공통 100%",
        "p.38: 진로선택 A=2등급, B=3등급, C=4등급, 부족 진로선택은 C(4등급)",
        "p.38: 학생부 반영점수 = 과목별 석차등급 환산점수 합 × 학생부총점 / 785",
        "p.32: 학교폭력 1~3호 0점, 4~5호 10점, 6~7호 25점, 8~9호 50점 감점",
    ]
