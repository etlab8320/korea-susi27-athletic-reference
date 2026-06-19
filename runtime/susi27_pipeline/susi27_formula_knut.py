from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "한국교통대학교"
PDF_PATH = "source_files/pdfs_official/한국교통대학교/2027_한국교통대학교_수시모집요강.pdf"
FORMULA_KEY = "KNUT_2027_OFFICIAL_RECORD_PRACTICAL_TOP_SUBJECTS"
ALLOWED_GROUPS = {"국어", "영어", "수학", "사회"}
GRADE_POINTS = {1: 100.0, 2: 95.0, 3: 90.0, 4: 85.0, 5: 80.0, 6: 75.0, 7: 70.0, 8: 65.0, 9: 60.0}
CAREER_POINTS = {"A": 100.0, "B": 90.0, "C": 80.0}


def _round(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    return int(_to_float(value, float(default)))


def _before_reflection_limit(subject: SubjectRecord, include_grade3_semester2: bool = False) -> bool:
    limit = (3, 2) if include_grade3_semester2 else (3, 1)
    return (_to_int(subject.grade), _to_int(subject.semester)) <= limit


def _group(subject: SubjectRecord) -> str:
    raw = str(subject.category or "")
    group = normalize_category(raw)
    if "역사" in raw or "도덕" in raw:
        return "사회"
    return group


def _regular_candidates(transcript: List[SubjectRecord], include_grade3_semester2: bool = False) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        group = _group(subject)
        grade = _to_int(subject.rank_grade, -1)
        if not _before_reflection_limit(subject, include_grade3_semester2) or group not in ALLOWED_GROUPS or grade not in GRADE_POINTS:
            continue
        rows.append({
            "index": index,
            "grade": subject.grade,
            "semester": subject.semester,
            "category": group,
            "subject": subject.subject,
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": grade,
            "point": GRADE_POINTS[grade],
            "source": "rank_grade",
        })
    return rows


def _career_candidates(transcript: List[SubjectRecord], include_grade3_semester2: bool = False) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        group = _group(subject)
        achievement = str(subject.achievement or "").strip().upper()
        if not _before_reflection_limit(subject, include_grade3_semester2) or group not in ALLOWED_GROUPS or achievement not in CAREER_POINTS:
            continue
        rows.append({
            "index": index,
            "grade": subject.grade,
            "semester": subject.semester,
            "category": group,
            "subject": subject.subject,
            "credit": _to_float(subject.credit, 1.0),
            "achievement": achievement,
            "point": CAREER_POINTS[achievement],
            "source": "career_achievement",
        })
    return rows


def _best(rows: List[Dict[str, Any]], count: int) -> List[Dict[str, Any]]:
    return sorted(rows, key=lambda row: (-row["point"], -row["credit"], row["subject"], row["index"]))[:count]


def _selected_subjects(transcript: List[SubjectRecord], include_grade3_semester2: bool = False) -> List[Dict[str, Any]]:
    regular = _regular_candidates(transcript, include_grade3_semester2)
    selected: List[Dict[str, Any]] = []
    for group in ["국어", "영어", "수학", "사회"]:
        selected.extend(_best([row for row in regular if row["category"] == group], 3))
    selected.extend(_best(_career_candidates(transcript, include_grade3_semester2), 3))
    return selected


def _weighted_average(selected: List[Dict[str, Any]]) -> float:
    credits = sum(_to_float(row.get("credit"), 0.0) for row in selected)
    if credits <= 0:
        return 0.0
    return sum(_to_float(row.get("point"), 0.0) * _to_float(row.get("credit"), 0.0) for row in selected) / credits


def _component(row: Dict[str, Any]) -> Tuple[float, float]:
    department = str(row.get("department", ""))
    if "스포츠의학" in department:
        return 600.0, 400.0
    return 300.0, 700.0


def _practical_score(attendance: Dict[str, Any], full_score: float) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        return min(full_score, max(0.0, sum(_to_float(score) for score in scores)))
    return full_score


def _major_credit_sum(transcript: List[SubjectRecord], include_grade3_semester2: bool = False) -> float:
    return sum(
        _to_float(subject.credit, 0.0)
        for subject in transcript
        if _before_reflection_limit(subject, include_grade3_semester2) and _group(subject) in {"국어", "영어", "수학", "사회", "과학"}
    )


def _bonus_rate(row: Dict[str, Any], transcript: List[SubjectRecord], include_grade3_semester2: bool = False) -> float:
    if _major_credit_sum(transcript, include_grade3_semester2) < 100.0:
        return 0.0
    track = str(row.get("admission_track", ""))
    if "일반" in track:
        return 0.10
    if "지역인재" in track:
        return 0.07
    return 0.0


def _violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get("school_violence_measures", attendance.get("school_violence_measure", ""))
    if isinstance(raw, list):
        return [_to_int(value) for value in raw if _to_int(value) > 0]
    if isinstance(raw, str) and "," in raw:
        return [_to_int(value) for value in raw.split(",") if _to_int(value) > 0]
    measure = _to_int(raw)
    return [measure] if measure > 0 else []


def _violence_deduction(attendance: Dict[str, Any]) -> float:
    measures = _violence_measures(attendance)
    if not measures:
        return 0.0
    table = {1: 1.0, 2: 2.0, 3: 3.0, 4: 4.0, 5: 5.0, 6: 6.0, 7: 7.0, 8: 8.0, 9: 9.0}
    counts: Dict[int, int] = {}
    for measure in measures:
        counts[measure] = min(5, counts.get(measure, 0) + 1)
    return sum(table.get(measure, 0.0) * count for measure, count in counts.items())


def calc_knut_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    include_grade3_semester2 = bool(attendance.get("include_grade3_semester2") or attendance.get("is_graduate"))
    selected = _selected_subjects(transcript, include_grade3_semester2)
    if not selected:
        return FormulaResult("missing_plugin", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], FORMULA_KEY, [PDF_PATH], ["반영 가능한 과목 없음"])
    base = _weighted_average(selected)
    bonus = base * _bonus_rate(row, transcript, include_grade3_semester2)
    violence = _violence_deduction(attendance)
    percent_score = min(100.0, max(0.0, base - violence + bonus))
    record_full, practical_full = _component(row)
    record_score = _round(percent_score * (record_full / 100.0))
    if attendance.get("practical_absent"):
        return FormulaResult("knut_practical_absent_ineligible", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record_score, record_full, practical_full, None, _round(base / 10.0), selected, FORMULA_KEY, [PDF_PATH], ["면접 또는 실기고사 결시자는 사정 대상에서 제외"])
    practical_score = _practical_score(attendance, practical_full)
    total = _round(record_score + practical_score)
    selected_summary = list(selected)
    selected_summary.append({"category": "교과", "subject": f"백분위 원점수 {base:g}, 가산점 {bonus:g}, 학교폭력 감점 {violence:g}", "point": record_score})
    evidence = [
        f"한국교통대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.22: 스포츠의학과 일반/지역인재 학생부교과 600점 + 실기 400점, 전 모집단위(간호학과 제외) 수능최저 없음",
        "p.44: 스포츠산업학과 실기/실적 일반/지역인재 학생부교과 300점 + 실기 700점, 수능최저 없음",
        "p.51: 예체능계열 반영교과 국어·영어·수학·사회, 반영교과별 상위 3과목, 진로선택 상위 3과목",
        "p.51: 졸업예정자는 3학년 1학기까지, 졸업자는 전학년 반영",
        "p.51-p.52: 등급점수 1등급 100, 2등급 95 ... 9등급 60; 학생부 반영점수 = (가중평균 - 학교폭력 감점 + 가산점) × B",
        "p.24/p.46: 실기 채점표와 종목별 만점, 스포츠의학 400점/스포츠산업 700점",
    ]
    warnings = ["별도 출결 배점 없음; practical_full_score 필드에는 실기 만점을 보관"]
    return FormulaResult("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record_score, record_full, practical_full, total, _round(base / 10.0), selected_summary, FORMULA_KEY, evidence, warnings)
