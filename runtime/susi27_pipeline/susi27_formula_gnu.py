from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "경상국립대학교"
PDF_PATH = "source_files/pdfs_official/경상국립대학교/2027_경상국립대학교_수시모집요강.pdf"
FORMULA_KEY = "GNU_2027_OFFICIAL_ARTS_PE_RECORD_PRACTICAL"
PDF_SHA256 = "e2f8f0b08975ea592f36a5589df3e82e84a511b6f7d0f79897032910723db58d"
TRACKS = {
    "체육교육과": {
        "record_full": 800.0,
        "record_base": 680.0,
        "regular_points": {1: 120.0, 2: 108.0, 3: 96.0, 4: 84.0, 5: 72.0, 6: 60.0, 7: 48.0, 8: 32.0, 9: 0.0},
        "career_points": {"A": 0.4, "B": 0.24, "C": 0.08},
        "practical_full": 200.0,
    },
    "스포츠헬스케어학과": {
        "record_full": 700.0,
        "record_base": 595.0,
        "regular_points": {1: 105.0, 2: 94.5, 3: 84.0, 4: 73.5, 5: 63.0, 6: 52.5, 7: 42.0, 8: 28.0, 9: 0.0},
        "career_points": {"A": 0.35, "B": 0.21, "C": 0.07},
        "practical_full": 300.0,
    },
}
REFLECTED = {"국어", "영어", "사회", "과학", "한국사"}
MIN_CREDITS = 66.0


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


def _within_period(subject: SubjectRecord) -> bool:
    grade = _to_int(getattr(subject, "grade", 0))
    semester = _to_int(getattr(subject, "semester", 0))
    return grade in {1, 2, 3} and semester in {1, 2} and not (grade == 3 and semester > 1)


def _category(subject: SubjectRecord) -> str:
    category = normalize_category(str(getattr(subject, "category", "") or ""))
    return "사회" if category == "한국사" else category


def _reflected(subject: SubjectRecord) -> bool:
    category = normalize_category(str(getattr(subject, "category", "") or ""))
    if category == "한국사":
        return True
    return category in REFLECTED


def _is_career(subject: SubjectRecord) -> bool:
    explicit = str(getattr(subject, "course_type", "") or getattr(subject, "교과구분", "") or "")
    if "진로" in explicit:
        return True
    return getattr(subject, "rank_grade", None) in (None, "") and str(getattr(subject, "achievement", "") or "").upper() in {"A", "B", "C"}


def _regular_rows(transcript: List[SubjectRecord], points: Dict[int, float]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_period(subject) or not _reflected(subject) or _is_career(subject):
            continue
        rank_grade = _to_int(getattr(subject, "rank_grade", None), -1)
        if 1 <= rank_grade <= 9:
            rows.append(_summary(subject, index, rank_grade, points[rank_grade], "rank_grade"))
    return rows


def _career_rows(transcript: List[SubjectRecord], points: Dict[str, float]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_period(subject) or not _reflected(subject) or not _is_career(subject):
            continue
        achievement = str(getattr(subject, "achievement", "") or "").strip().upper()
        if achievement in points:
            rows.append(_summary(subject, index, achievement, points[achievement], "career_achievement"))
    return rows


def _summary(subject: SubjectRecord, index: int, converted: Any, point: float, source: str) -> Dict[str, Any]:
    return {
        "index": index,
        "grade": _to_int(getattr(subject, "grade", 0)),
        "semester": _to_int(getattr(subject, "semester", 0)),
        "category": _category(subject),
        "subject": str(getattr(subject, "subject", "") or ""),
        "credit": _to_float(getattr(subject, "credit", 1.0), 1.0),
        "converted_grade": converted,
        "point": point,
        "source": source,
    }


def _regular_score(rows: List[Dict[str, Any]], points: Dict[int, float]) -> Tuple[float, List[Dict[str, Any]]]:
    selected = list(rows)
    credit_sum = sum(_to_float(row["credit"]) for row in selected)
    if credit_sum < MIN_CREDITS:
        missing = _round(MIN_CREDITS - credit_sum)
        selected.append({
            "category": "부족 이수단위",
            "subject": f"최소 66단위 부족분 {missing:g}단위 9등급 처리",
            "credit": missing,
            "converted_grade": 9,
            "point": points[9],
            "source": "official_min_66_missing_grade9",
        })
        credit_sum = MIN_CREDITS
    if credit_sum <= 0:
        return 0.0, selected
    score = sum(_to_float(row["point"]) * _to_float(row["credit"]) for row in selected) / credit_sum
    return _round(score), selected


def _career_score(rows: List[Dict[str, Any]]) -> Tuple[float, List[Dict[str, Any]]]:
    by_category: Dict[str, List[Dict[str, Any]]] = {category: [] for category in ["국어", "영어", "사회", "과학"]}
    for row in rows:
        category = row["category"]
        if category == "한국사":
            category = "사회"
        if category in by_category:
            by_category[category].append(row)
    selected: List[Dict[str, Any]] = []
    category_scores: List[float] = []
    for category in ["국어", "영어", "사회", "과학"]:
        ranked = sorted(by_category[category], key=lambda row: (-_to_float(row["point"]), -_to_float(row["credit"]), row["index"]))[:3]
        selected.extend(ranked)
        category_scores.append(sum(_to_float(row["point"]) for row in ranked) / 3.0 if ranked else 0.0)
    return _round(sum(category_scores) / 4.0), selected


def _record_score(department: str, transcript: List[SubjectRecord]) -> Tuple[float, float | None, List[Dict[str, Any]]]:
    rule = TRACKS[department]
    regular_score, regular_selected = _regular_score(_regular_rows(transcript, rule["regular_points"]), rule["regular_points"])
    career_score, career_selected = _career_score(_career_rows(transcript, rule["career_points"]))
    selected = regular_selected + career_selected
    record = _round(rule["record_base"] + regular_score + career_score)
    grade_terms = [(_to_float(row["converted_grade"]), _to_float(row["credit"], 1.0)) for row in regular_selected if isinstance(row.get("converted_grade"), int)]
    avg_grade = _round(sum(g * c for g, c in grade_terms) / sum(c for _, c in grade_terms), "0.001") if grade_terms else None
    selected.append({"category": "학생부", "subject": f"기본 {rule['record_base']} + 일반 {regular_score:.2f} + 진로 {career_score:.2f}", "point": record, "source": "official_record_formula"})
    return record, avg_grade, selected


def _practical_score(department: str, attendance: Dict[str, Any]) -> float:
    full_score = TRACKS[department]["practical_full"]
    if attendance.get("practical_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        return min(full_score, max(0.0, sum(_to_float(score) for score in scores)))
    if isinstance(scores, dict):
        return min(full_score, max(0.0, sum(_to_float(score) for score in scores.values())))
    return full_score


def _violence(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0))
    if isinstance(raw, str) and "," in raw:
        values = raw.split(",")
    elif isinstance(raw, list):
        values = raw
    else:
        values = [raw]
    measures = [_to_int(value) for value in values if _to_int(value) > 0]
    measure = max(measures) if measures else 0
    if measure in {1, 2, 3}:
        return 10.0
    if measure in {4, 5}:
        return 30.0
    if measure in {6, 7}:
        return 100.0
    if measure in {8, 9}:
        return 200.0
    return 0.0


def calc_gnu_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    department = str(row.get("department", "") or "")
    track = str(row.get("admission_track", "") or "")
    if department not in TRACKS:
        return FormulaResult("missing_plugin", UNIVERSITY, department, track, None, None, None, None, None, [], FORMULA_KEY, _evidence(), ["경상국립대 체육계열 공식 산식 대상 외 row"])
    record, avg_grade, selected = _record_score(department, transcript)
    practical = _practical_score(department, attendance)
    if attendance.get("practical_absent"):
        return FormulaResult("gnu_practical_absent_ineligible", UNIVERSITY, department, track, None, TRACKS[department]["record_full"], TRACKS[department]["practical_full"], None, avg_grade, selected, FORMULA_KEY, _evidence(), ["실기고사 미응시자는 불합격"])
    deduction = _violence(attendance)
    if deduction:
        selected.append({"category": "학교폭력", "subject": "전형총점 감점", "point": -deduction, "source": "official_school_violence"})
    total = _round(record + practical - deduction)
    return FormulaResult("ready", UNIVERSITY, department, track, record, TRACKS[department]["record_full"], TRACKS[department]["practical_full"], total, avg_grade, selected, FORMULA_KEY, _evidence(), [])


def _evidence() -> List[str]:
    return [
        f"경상국립대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"입학처 공식 PDF SHA256 {PDF_SHA256}",
        "공식 페이지: https://new.gnu.ac.kr/new/cm/cntnts/cntntsView.do?cntntsId=8788&mi=4928&sysId=new",
        "p.29: 학생부교과(일반전형) 체육교육과 교과800+실기200, 스포츠헬스케어학과 교과700+실기300",
        "p.29: 체육교육과 학생부 기본680/실질120, 실기 기본140/실질60; 스포츠헬스케어학과 학생부 기본595/실질105, 실기 기본234/실질66",
        "p.29: 학교폭력 1~3호 10점, 4~5호 30점, 6~7호 100점, 8~9호 200점 감점",
        "p.51-p.52: 예체능계열 국어·영어·사회(한국사 포함)·과학 반영, 수학 미반영, 3학년 1학기까지, 최소 66단위 부족분 9등급 처리",
        "p.51: 체육교육과 등급환산 1등급120~9등급0, 스포츠헬스케어학과 1등급105~9등급0",
        "p.52: 진로선택 체육교육과 A=0.4/B=0.24/C=0.08, 스포츠헬스케어학과 A=0.35/B=0.21/C=0.07",
        "p.63-p.66: 체육교육과 육상80, 체조60, 구기 선택60 총 200",
        "p.67-p.69: 스포츠헬스케어학과 학생부교과 일반 Z-런100, 제자리멀리뛰기100, 윗몸일으키기100 총 300",
    ]
