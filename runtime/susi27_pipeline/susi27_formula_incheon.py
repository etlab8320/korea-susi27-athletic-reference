from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "인천대학교"
PDF_PATH = "source_files/pdfs_official/인천대학교/2027_인천대학교_수시모집요강.pdf"
FORMULA_KEY = "INCHEON_2027_OFFICIAL_PRACTICAL_RECORD_BY_DEPARTMENT"
FORMULA_KEYS = {
    "스포츠과학부": "INU_2027_SPORTSCI_PRACTICAL_KOR40_ENG30_SOC30_ALLSUBJ_CREDITWEIGHTED_GRADE200BASE_TO_3_1_CAREER_NA",
    "스포츠의학부": "INU_2027_SPORTSMED_PRACTICAL_KOR40_ENG30_SOCorSCI_TOPGROUP30_CREDITWEIGHTED_GRADE200BASE_TO_3_1_GASAN05_CAREER_NA",
    "체육교육과": "INU_2027_PEEDU_PRACTICAL_KOR40_ENG30_SOC30_ALLSUBJ_CREDITWEIGHTED_GRADE200BASE_TO_3_1_INTERVIEW20_CAREER_NA",
}
NON_CALC_KEYS = {
    ("스포츠의학부", "자기추천"): "INU_2027_SPORTSMED_SELFREC_DOC100_4X_THEN_DOC70_INTERVIEW30_NONCALC",
}
GRADE_BANDS = [
    (1.00, 1.49, 200.00), (1.50, 1.99, 199.80), (2.00, 2.24, 199.40),
    (2.25, 2.49, 199.00), (2.50, 2.74, 198.60), (2.75, 2.99, 198.20),
    (3.00, 3.24, 197.40), (3.25, 3.49, 196.60), (3.50, 3.74, 195.80),
    (3.75, 3.99, 195.00), (4.00, 4.24, 193.40), (4.25, 4.49, 191.80),
    (4.50, 4.74, 190.20), (4.75, 4.99, 188.60), (5.00, 5.49, 185.40),
    (5.50, 5.99, 182.20), (6.00, 6.99, 174.00), (7.00, 7.99, 137.00),
    (8.00, 9.00, 100.00),
]
PRACTICAL_EVENTS = {
    "스포츠과학부": (300.0, ["제자리멀리뛰기", "20m왕복달리기"]),
    "스포츠의학부": (300.0, ["메디신볼던지기", "제자리멀리뛰기", "100m달리기"]),
    "체육교육과": (200.0, ["농구왕복레이업슛(1분)", "제자리멀리뛰기", "메디신볼던지기"]),
}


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


def _within_limit(subject: SubjectRecord) -> bool:
    grade = _to_int(subject.grade)
    semester = _to_int(subject.semester)
    return grade in {1, 2, 3} and semester in {1, 2} and not (grade == 3 and semester > 1)


def _category(subject: SubjectRecord) -> str:
    category = normalize_category(str(subject.category or ""))
    if category == "한국사":
        return "사회"
    return category


def _category_average(transcript: List[SubjectRecord], category: str) -> Tuple[float, float, List[Dict[str, Any]]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        rank_grade = _to_int(subject.rank_grade, -1)
        if not _within_limit(subject) or _category(subject) != category:
            continue
        if 1 <= rank_grade <= 9:
            rows.append({
                "index": index,
                "category": category,
                "subject": str(subject.subject or ""),
                "credit": _to_float(subject.credit, 1.0),
                "converted_grade": rank_grade,
                "source": "rank_grade",
            })
    credits = sum(_to_float(row["credit"], 0.0) for row in rows)
    if credits <= 0:
        return 9.0, 100.0, [{"category": category, "subject": f"{category} 반영과목 없음", "credit": 0, "converted_grade": 9, "point": 100.0, "source": "official_missing_category_grade9"}]
    avg = sum(_to_float(row["converted_grade"]) * _to_float(row["credit"]) for row in rows) / credits
    point = _grade_point(avg)
    return _round(avg, "0.001"), point, rows


def _grade_point(avg_grade: float) -> float:
    for low, high, point in GRADE_BANDS:
        if low <= avg_grade <= high:
            return point
    return 100.0 if avg_grade > 9 else 200.0


def _record_score(department: str, transcript: List[SubjectRecord]) -> Tuple[float, float, List[Dict[str, Any]]]:
    selected: List[Dict[str, Any]] = []
    components: List[Tuple[str, float, float]] = []
    reflected_categories = ["국어", "영어"]
    for category, weight in [("국어", 0.40), ("영어", 0.30)]:
        avg, point, rows = _category_average(transcript, category)
        selected.extend(rows)
        components.append((category, point, weight))
    if department == "스포츠의학부":
        social_avg, social_point, social_rows = _category_average(transcript, "사회")
        science_avg, science_point, science_rows = _category_average(transcript, "과학")
        if science_point > social_point:
            selected.extend(science_rows)
            components.append(("과학", science_point, 0.30))
            reflected_categories.append("과학")
        else:
            selected.extend(social_rows)
            components.append(("사회", social_point, 0.30))
            reflected_categories.append("사회")
    else:
        avg, point, rows = _category_average(transcript, "사회")
        selected.extend(rows)
        components.append(("사회", point, 0.30))
    score = sum(point * weight for _, point, weight in components)
    if department == "스포츠의학부":
        reflected_credits = _all_reflected_credits(transcript, reflected_categories)
        score += reflected_credits * 0.05
        selected.append({"category": "환산", "subject": "스포츠의학부 반영교과 이수단위 × 0.05", "point": _round(reflected_credits * 0.05)})
    avg_grade = _round(sum(_to_float(row.get("converted_grade"), 0.0) for row in selected if row.get("converted_grade")) / max(1, len([row for row in selected if row.get("converted_grade")])), "0.001")
    selected.append({"category": "교과", "subject": "교과군 환산점수 × 반영비율", "point": _round(score)})
    return _round(score), avg_grade, selected


def _all_reflected_credits(transcript: List[SubjectRecord], categories: List[str]) -> float:
    reflected = set(categories)
    total = 0.0
    for subject in transcript:
        if _within_limit(subject) and _category(subject) in reflected:
            total += _to_float(subject.credit, 0.0)
    return total


def _practical_score(department: str, attendance: Dict[str, Any]) -> float:
    full_score = PRACTICAL_EVENTS.get(department, (0.0, []))[0]
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        return min(full_score, max(0.0, sum(_to_float(score) for score in scores)))
    return full_score


def _interview_score(department: str, attendance: Dict[str, Any]) -> float:
    if department != "체육교육과":
        return 0.0
    if attendance.get("interview_score") not in (None, ""):
        return min(100.0, max(0.0, _to_float(attendance.get("interview_score"))))
    return 100.0


def _violence(attendance: Dict[str, Any]) -> Tuple[float, bool]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [_to_int(value) for value in raw if value not in (None, "")]
    if not measures:
        return 0.0, False
    measure = max(measures)
    if measure in {6, 7, 8, 9}:
        return 0.0, True
    if measure in {2, 3}:
        return 5.0, False
    if measure in {4, 5}:
        return 15.0, False
    return 0.0, False


def calc_incheon_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    department = str(row.get("department", "") or "")
    track = str(row.get("admission_track", "") or "")
    if track != "실기우수자" or department not in PRACTICAL_EVENTS:
        formula_key = NON_CALC_KEYS.get((department, track), FORMULA_KEY)
        return FormulaResult("non_calculation_track", UNIVERSITY, department, track, None, None, None, None, None, [], formula_key, _evidence(), ["인천대 정량 실기우수자 체육계열 대상 외 전형"])
    formula_key = FORMULA_KEYS.get(department, FORMULA_KEY)
    record, avg_grade, selected = _record_score(department, transcript)
    practical_full = PRACTICAL_EVENTS[department][0]
    if department == "체육교육과":
        practical_full += 100.0
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return FormulaResult("practical_absent_ineligible", UNIVERSITY, department, track, record, 200.0, practical_full, None, avg_grade, selected, formula_key, _evidence(), ["실기고사 미응시자는 불합격"])
    if department == "체육교육과" and attendance.get("interview_absent"):
        return FormulaResult("interview_absent_ineligible", UNIVERSITY, department, track, record, 200.0, practical_full, None, avg_grade, selected, formula_key, _evidence(), ["면접고사 미응시자는 불합격"])
    practical = _practical_score(department, attendance)
    interview = _interview_score(department, attendance)
    deduction, ineligible = _violence(attendance)
    if ineligible:
        return FormulaResult("incheon_school_violence_ineligible", UNIVERSITY, department, track, None, 200.0, practical_full, None, avg_grade, selected, formula_key, _evidence(), ["학교폭력 6~9호는 부적격"])
    total = _round(record + practical + interview - deduction)
    if interview:
        selected.append({"category": "면접", "subject": "체육교육과 면접고사", "point": interview})
    if deduction:
        selected.append({"category": "학교폭력", "subject": "실기우수자 전형만점 500 기준 감점", "point": -deduction})
    warnings = []
    return FormulaResult("ready", UNIVERSITY, department, track, record, 200.0, practical_full, total, avg_grade, selected, formula_key, _evidence(), warnings)


def _evidence() -> List[str]:
    return [
        f"인천대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "입학처 수시모집요강 직접 다운로드 SHA256 72c08433d71c39a461eb47ee25c3b538360b6ab920eb70c40855a83102130092",
        "p.38: 스포츠과학부 일괄합산 학생부교과 40%(200점) + 실기 60%(300점)",
        "p.38: 스포츠의학부 1단계 학생부 200점, 2단계 학생부 200점 + 실기 300점",
        "p.38: 체육교육과 1단계 학생부 200점, 2단계 학생부 200점 + 면접 100점 + 실기 200점",
        "p.38-p.39: 스포츠과학부·체육교육과 국어40/영어30/사회30, 스포츠의학부 국어40/영어30/사회 또는 과학30",
        "p.41: 스포츠과학부 제자리멀리뛰기 150, 20m왕복달리기 150; 스포츠의학부 메디신볼던지기·제자리멀리뛰기·100m달리기 각 100; 체육교육과 농구왕복레이업슛 80, 제자리멀리뛰기 60, 메디신볼던지기 60",
        "p.52-p.53: 교과군별 석차등급 환산점수 산출, 실기우수자 스포츠과학부·스포츠의학부·체육교육과 환산점수표 200점 기준",
        "p.52: 스포츠의학부는 반영교과 이수단위 × 0.05 가산점 적용",
        "p.52: 학교폭력 실기우수자 1호 없음, 2~3호 1%, 4~5호 3%, 6~9호 부적격; 감점은 만점 기준",
    ]
