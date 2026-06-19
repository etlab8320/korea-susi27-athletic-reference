from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "나사렛대학교"
PDF_PATH = "source_files/pdfs_official/나사렛대학교/2027_나사렛대학교_수시모집요강.pdf"
FORMULA_KEY = "NAZARETH_2027_OFFICIAL_REHAB_SPORTS_RECORD100_PRACTICAL900"
TAEKWONDO_FORMULA_KEY = "NAZARETH_2027_TAEKWONDO_INTERVIEW300_PRACTICAL700"
ALLOWED_TRACKS = {"일반학생", "농어촌학생", "기초생활/차상위"}
TAEKWONDO_TRACKS = {"일반학생", "농어촌학생", "기초생활/차상위", "기초생활수급자 등"}
CAREER_GRADES = {"A": 2, "B": 4, "C": 6, "D": 8, "E": 8}
GRADE_SCORE_BANDS = [
    (1.00, 1.50, 100.0), (1.51, 1.90, 98.0), (1.91, 2.40, 96.0),
    (2.41, 2.90, 94.0), (2.91, 3.40, 92.0), (3.41, 4.00, 90.0),
    (4.01, 4.70, 88.0), (4.71, 5.40, 86.0), (5.41, 6.00, 84.0),
    (6.01, 6.50, 82.0), (6.51, 7.00, 80.0), (7.01, 7.50, 78.0),
    (7.51, 8.00, 76.0), (8.01, 8.50, 74.0), (8.51, 9.00, 72.0),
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


def _is_graduate(attendance: Dict[str, Any]) -> bool:
    if attendance.get("is_graduate") not in (None, ""):
        return bool(attendance.get("is_graduate"))
    status = str(attendance.get("graduation_status", "") or "").lower()
    return status in {"graduate", "graduated", "졸업", "졸업자"}


def _within_semester(subject: SubjectRecord, attendance: Dict[str, Any]) -> bool:
    grade = _to_int(subject.grade)
    semester = _to_int(subject.semester)
    if grade < 1 or grade > 3:
        return False
    if grade == 3 and semester > (2 if _is_graduate(attendance) else 1):
        return False
    return semester in {1, 2}


def _group(subject: SubjectRecord) -> str:
    normalized = normalize_category(str(subject.category or ""))
    if normalized == "한국사":
        return "사회"
    return normalized


def _converted_grade(subject: SubjectRecord) -> int | None:
    rank_grade = _to_int(subject.rank_grade, -1)
    if 1 <= rank_grade <= 9:
        return rank_grade
    achievement = str(subject.achievement or "").strip().upper()
    return CAREER_GRADES.get(achievement)


def _subject_rows(transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        group = _group(subject)
        converted = _converted_grade(subject)
        if not _within_semester(subject, attendance) or group not in {"국어", "영어", "수학", "사회", "과학"}:
            continue
        if converted is None:
            continue
        rows.append({
            "index": index,
            "grade": _to_int(subject.grade),
            "semester": _to_int(subject.semester),
            "category": group,
            "subject": str(subject.subject or ""),
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": converted,
            "source": "rank_grade" if subject.rank_grade is not None else "career_achievement",
        })
    return rows


def _weighted_average(rows: List[Dict[str, Any]]) -> float:
    credits = sum(_to_float(row.get("credit"), 0.0) for row in rows)
    if credits <= 0:
        return 9.0
    total = sum(_to_float(row.get("converted_grade")) * _to_float(row.get("credit"), 0.0) for row in rows)
    return total / credits


def _grade_average(rows: List[Dict[str, Any]], grade: int) -> Tuple[float, List[Dict[str, Any]]]:
    group_rows: List[Dict[str, Any]] = []
    for group in ["국어", "영어", "수학", "사회", "과학"]:
        items = [row for row in rows if row["grade"] == grade and row["category"] == group]
        if items:
            avg = _weighted_average(items)
            group_rows.append({"grade": grade, "category": group, "subject": f"{grade}학년 {group} 평균", "converted_grade": _round(avg, "0.001"), "rows": items})
    selected = sorted(group_rows, key=lambda row: (row["converted_grade"], row["category"]))[:3]
    while len(selected) < 3:
        selected.append({"grade": grade, "category": "부족교과", "subject": f"{grade}학년 부족교과 {len(selected) + 1}", "converted_grade": 9.0, "source": "official_missing_group_grade9"})
    return sum(row["converted_grade"] for row in selected) / 3.0, selected


def _reflected_average(transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> Tuple[float, List[Dict[str, Any]]]:
    rows = _subject_rows(transcript, attendance)
    first, s1 = _grade_average(rows, 1)
    second, s2 = _grade_average(rows, 2)
    third, s3 = _grade_average(rows, 3)
    reflected = (first * 0.30) + (second * 0.35) + (third * 0.35)
    return _round(reflected, "0.001"), s1 + s2 + s3


def _record_score(avg_grade: float) -> float:
    for low, high, score in GRADE_SCORE_BANDS:
        if low <= avg_grade <= high:
            return score
    return 72.0 if avg_grade > 9 else 100.0


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return min(900.0, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        total = sum(_to_float(score) for score in scores)
        return min(900.0, max(0.0, total * 10.0 if total <= 90 else total))
    return 900.0


def _taekwondo_practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return min(700.0, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return min(700.0, max(0.0, sum(_to_float(score) for score in scores.values())))
    if isinstance(scores, list):
        return min(700.0, max(0.0, sum(_to_float(score) for score in scores)))
    return 700.0


def _interview_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("interview_score") not in (None, ""):
        return min(300.0, max(210.0, _to_float(attendance.get("interview_score"))))
    return 300.0


def _violence_deduction(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures", attendance.get("school_violence_measure", attendance.get("학교폭력조치", "")))
    if isinstance(raw, list):
        measures = [_to_int(value) for value in raw]
    elif isinstance(raw, str) and "," in raw:
        measures = [_to_int(value) for value in raw.split(",")]
    else:
        measures = [_to_int(raw)]
    table = {1: 10.0, 2: 12.0, 3: 14.0, 4: 16.0, 5: 18.0, 6: 20.0, 7: 24.0, 8: 28.0, 9: 30.0}
    return min(50.0, sum(table.get(measure, 0.0) for measure in measures))


def calc_nazareth_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    track = str(row.get("admission_track", "") or "")
    department = str(row.get("department", "") or "")
    if "태권도" in department:
        if track not in TAEKWONDO_TRACKS:
            return FormulaResult("missing_plugin", UNIVERSITY, department, track, None, None, None, None, None, [], TAEKWONDO_FORMULA_KEY, [PDF_PATH], ["지원하지 않는 태권도학과 전형명"])
        interview = _interview_score(attendance)
        practical = _taekwondo_practical_score(attendance)
        deduction = _violence_deduction(attendance)
        total = _round(interview + practical - deduction)
        selected = [
            {"category": "면접", "subject": "면접고사", "point": interview},
            {"category": "실기", "subject": "태권도학과 실기고사", "point": practical},
        ]
        if deduction:
            selected.append({"category": "학교폭력", "subject": "전형총점 감점", "point": -deduction})
        evidence = [
            f"나사렛대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
            "p.27-p.28: 태권도학과 실기위주 면접 30%(300/210) + 실기 70%(700/0) = 1000점",
            "p.28/p.35: 태권도학과 실기 공통 기본발차기 및 품새/겨루기/시범 중 선택",
            "p.37: 학교폭력 조치사항 감점",
        ]
        return FormulaResult("ready", UNIVERSITY, department, track, interview, 300.0, 700.0, total, None, selected, TAEKWONDO_FORMULA_KEY, evidence, [])
    if track not in ALLOWED_TRACKS:
        return FormulaResult("missing_plugin", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [PDF_PATH], ["지원하지 않는 전형명"])

    avg_grade, selected = _reflected_average(transcript, attendance)
    record = _record_score(avg_grade)
    practical = _practical_score(attendance)
    deduction = _violence_deduction(attendance)
    total = _round(record + practical - deduction)
    selected_summary = list(selected)
    selected_summary.append({"category": "학생부", "subject": f"학년별 가중 평균등급 {avg_grade:.3f}", "point": record})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "전형총점 감점", "point": -deduction})

    evidence = [
        f"나사렛대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "입학처 수시 모집요강 PDF viewer 다운로드 SHA256 e90a04b7cf9e1786c345d41d84b952971fa616023e9e5ebc1d20fb05991291bc",
        "p.27: 재활스포츠학부 일반학생 65명, 농어촌학생 2명, 기초생활수급자 등 1명",
        "p.27: 재활스포츠학부 실기위주 학생부 교과성적 10%(100/72) + 실기 90%(900/450)",
        "p.30: 국어·수학·영어·사회·과학 우수 3개 교과별 전 과목, 졸업예정자 3-1/졸업자 3-2, 학년별 30/35/35",
        "p.31: 그 외 전형 학생부교과 점수표 1.00~1.50=100 ... 8.51~9.00=72",
        "p.34-p.35: 재활스포츠학부 실기 제자리멀리뛰기·왕복달리기·윗몸일으키기, 원점수 합계 90점",
        "p.37: 학교폭력 조치사항 1호 10점, 2호 12점, 3호 14점, 4호 16점, 5호 18점, 6호 20점, 7호 24점, 8호 28점, 9호 30점, 중복 최대 50점",
    ]
    return FormulaResult("ready", UNIVERSITY, row.get("department", ""), track, record, 100.0, 900.0, total, avg_grade, selected_summary, FORMULA_KEY, evidence, [])
