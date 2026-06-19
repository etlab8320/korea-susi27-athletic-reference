from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "동의대학교"
PDF_PATH = "source_files/pdfs_official/동의대학교/2027_동의대학교_수시모집요강.pdf"
FORMULA_KEY = "DEU_2027_OFFICIAL_SILGI_TOP12_RECORD_PRACTICAL"
NON_CALC_KEY = "DEU_2027_SCHOOL_LIFE_HOLISTIC_NON_CALCULATION"
PDF_SHA256 = "505ae419a43f0487aa62118213bf0e703a6bf50a6af53e65844fcb5840ca537a"
GRADE_POINTS = {1: 25.0, 2: 22.0, 3: 19.0, 4: 16.0, 5: 13.0, 6: 10.0, 7: 7.0, 8: 4.0, 9: 0.0}
CAREER_TO_GRADE = {"A": 1, "B": 3, "C": 5}
REFLECTED = {"국어", "수학", "영어", "한국사", "사회", "과학"}
TRACKS = {
    "체육학과": {
        "record_full": 300.0,
        "practical_full": 700.0,
        "events": {"제자리 멀리뛰기": 240.0, "메디신볼 던지기": 230.0, "Z-런": 230.0},
    },
    "레저스포츠학과": {
        "record_full": 300.0,
        "practical_full": 700.0,
        "events": {"제자리 멀리뛰기": 350.0, "Z-런": 350.0},
    },
    "태권도학과": {
        "record_full": 300.0,
        "practical_full": 700.0,
        "events": {"기초실기": 200.0, "응용실기": 500.0},
    },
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


def _formula_key(row: Dict[str, Any], fallback: str) -> str:
    value = row.get("score_logic_json")
    if isinstance(value, dict):
        return str(value.get("formula_key") or fallback)
    if isinstance(value, str):
        try:
            payload = json.loads(value or "{}")
            return str(payload.get("formula_key") or fallback)
        except json.JSONDecodeError:
            return fallback
    return fallback


def _within_period(subject: SubjectRecord) -> bool:
    grade = _to_int(getattr(subject, "grade", 0))
    semester = _to_int(getattr(subject, "semester", 0))
    return grade in {1, 2, 3} and semester in {1, 2} and not (grade == 3 and semester > 1)


def _category(subject: SubjectRecord) -> str:
    category = normalize_category(str(getattr(subject, "category", "") or ""))
    return "사회" if category == "한국사" else category


def _reflected(subject: SubjectRecord) -> bool:
    category = normalize_category(str(getattr(subject, "category", "") or ""))
    return category in REFLECTED


def _is_career(subject: SubjectRecord) -> bool:
    explicit = str(getattr(subject, "course_type", "") or getattr(subject, "교과구분", "") or "")
    if "진로" in explicit:
        return True
    return getattr(subject, "rank_grade", None) in (None, "") and str(getattr(subject, "achievement", "") or "").upper() in CAREER_TO_GRADE


def _converted_grade(subject: SubjectRecord) -> int | None:
    if _is_career(subject):
        achievement = str(getattr(subject, "achievement", "") or "").strip().upper()
        return CAREER_TO_GRADE.get(achievement)
    rank_grade = _to_int(getattr(subject, "rank_grade", None), -1)
    return rank_grade if 1 <= rank_grade <= 9 else None


def _subject_rows(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_period(subject) or not _reflected(subject):
            continue
        grade = _converted_grade(subject)
        if grade is None:
            continue
        rows.append({
            "index": index,
            "grade": _to_int(getattr(subject, "grade", 0)),
            "semester": _to_int(getattr(subject, "semester", 0)),
            "category": _category(subject),
            "subject": str(getattr(subject, "subject", "") or ""),
            "credit": _to_float(getattr(subject, "credit", 1.0), 1.0),
            "converted_grade": grade,
            "point": GRADE_POINTS[grade],
            "source": "career_achievement" if _is_career(subject) else "rank_grade",
        })
    return rows


def _record_score(transcript: List[SubjectRecord]) -> Tuple[float, float | None, List[Dict[str, Any]], List[str]]:
    rows = _career_limited_rows(_subject_rows(transcript))
    rows = sorted(rows, key=lambda row: (-_to_float(row["point"]), row["converted_grade"], row["index"]))
    selected = rows[:12]
    warnings: List[str] = []
    if len(selected) < 12:
        missing = 12 - len(selected)
        warnings.append(f"반영 가능 과목이 12개 미만이라 실제 반영과목 {len(selected)}개 점수만 합산")
    score = _round(sum(_to_float(row["point"]) for row in selected))
    avg_grade = _round(sum(_to_float(row["converted_grade"]) for row in selected) / len(selected), "0.001") if selected else None
    selected.append({"category": "학생부", "subject": "상위 12과목 등급별 점수 합산", "point": score, "source": "official_record_formula"})
    return score, avg_grade, selected, warnings


def _career_limited_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    career = [row for row in rows if row.get("source") == "career_achievement"]
    regular = [row for row in rows if row.get("source") != "career_achievement"]
    career = sorted(career, key=lambda row: (-_to_float(row["point"]), row["converted_grade"], row["index"]))[:2]
    return regular + career


def _practical_score(department: str, attendance: Dict[str, Any]) -> float:
    full_score = TRACKS[department]["practical_full"]
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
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
    measure = _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))
    if 4 <= measure <= 7:
        return 36.0
    if 8 <= measure <= 9:
        return 72.0
    return 0.0


def calc_deu_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    department = str(row.get("department", "") or "")
    track = str(row.get("admission_track", "") or "")
    if department not in TRACKS or "실기우수자" not in track:
        return FormulaResult("non_calculation_track", UNIVERSITY, department, track, None, None, None, None, None, [], _formula_key(row, NON_CALC_KEY), _evidence(), ["동의대 학교생활우수자는 학생부종합 정성평가 전형으로 교과 환산 자동 산출 대상 아님"])
    record, avg_grade, selected, warnings = _record_score(transcript)
    practical = _practical_score(department, attendance)
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return FormulaResult("deu_practical_absent_ineligible", UNIVERSITY, department, track, None, 300.0, 700.0, None, avg_grade, selected, FORMULA_KEY, _evidence(), ["실기고사 또는 한 종목 결시자는 불합격"])
    deduction = _violence(attendance)
    if deduction:
        selected.append({"category": "학교폭력", "subject": "전형총점 감점", "point": -deduction, "source": "official_school_violence"})
    total = max(0.0, _round(record + practical - deduction))
    return FormulaResult("ready", UNIVERSITY, department, track, record, 300.0, 700.0, total, avg_grade, selected, FORMULA_KEY, _evidence(), warnings)


def _evidence() -> List[str]:
    return [
        f"동의대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"입학처 공식 PDF SHA256 {PDF_SHA256}",
        "공식 페이지: https://ipsi.deu.ac.kr/submenu.do?menuord=1",
        "p.34: 실기우수자전형 체육학과 30명, 레저스포츠학과 24명",
        "p.34-p.35: 실기우수자전형 태권도학과 24명, 학생부교과 30%, 실기 70%, 수능최저 없음",
        "p.34: 실기우수자전형 학생부교과 30%, 실기 70%, 수능최저 없음",
        "p.36-p.39: 체육학과 제자리 멀리뛰기 240, 메디신볼 던지기 230, Z-런 230; 레저스포츠학과 제자리 멀리뛰기 350, Z-런 350",
        "p.40: 태권도학과 기초실기 200점 + 응용실기 500점",
        "p.57-p.59: 1학년 1학기~3학년 1학기, 국어·수학·영어·한국사·사회·과학 중 상위 12과목, 진로선택 A=1/B=3/C=5, 단위수 미반영",
        "p.58-p.59: 전 전형 등급별 점수 25/22/19/16/13/10/7/4/0, 실기우수자 기본점수 0",
        "p.65: 실기우수자 학교폭력 1~3호 미반영, 4~7호 36점 감점, 8~9호 72점 감점",
    ]
