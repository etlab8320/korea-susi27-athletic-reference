from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "조선대학교"
PDF_PATH = "source_files/pdfs_official/조선대학교/2027_조선대학교_수시모집요강.pdf"
FORMULA_KEY = "CHOSUN_2027_OFFICIAL_RECORD500_PRACTICAL500"
NON_CALC_KEY = "CHOSUN_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"
PDF_SHA256 = "67183fa187bfc40276219853d099c28b1a4b0224322a068bf628c4b836bcb7a6"
REGULAR_POINTS = {1: 40.0, 2: 36.0, 3: 32.0, 4: 28.0, 5: 24.0, 6: 20.0, 7: 16.0, 8: 12.0, 9: 0.0}
CAREER_POINTS = {"A": 10.0, "B": 8.0, "C": 6.0}
TARGET_ROWS = {
    ("스포츠산업학과", "학생부교과 일반"): (500.0, 0.0),
    ("체육학과", "실기"): (500.0, 500.0),
    ("라이프케어(체육학과 전공자율선택)", "실기"): (500.0, 500.0),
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


def _within_period(subject: SubjectRecord) -> bool:
    grade = _to_int(getattr(subject, "grade", 0))
    semester = _to_int(getattr(subject, "semester", 0))
    return grade in {1, 2, 3} and semester in {1, 2} and not (grade == 3 and semester > 1)


def _category(subject: SubjectRecord) -> str:
    category = normalize_category(str(getattr(subject, "category", "") or ""))
    return category


def _reflected(subject: SubjectRecord) -> bool:
    return _category(subject) in {"국어", "수학", "영어", "사회", "과학", "한국사"}


def _is_career(subject: SubjectRecord) -> bool:
    explicit = str(getattr(subject, "course_type", "") or getattr(subject, "교과구분", "") or "")
    if "진로" in explicit:
        return True
    return getattr(subject, "rank_grade", None) in (None, "") and str(getattr(subject, "achievement", "") or "").upper() in CAREER_POINTS


def _regular_rows(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_period(subject) or not _reflected(subject) or _is_career(subject):
            continue
        rank_grade = _to_int(getattr(subject, "rank_grade", None), -1)
        if 1 <= rank_grade <= 9:
            rows.append(_summary(subject, index, rank_grade, REGULAR_POINTS[rank_grade], "rank_grade"))
    return rows


def _career_rows(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_period(subject) or not _reflected(subject) or not _is_career(subject):
            continue
        achievement = str(getattr(subject, "achievement", "") or "").upper()
        if achievement in CAREER_POINTS:
            rows.append(_summary(subject, index, achievement, CAREER_POINTS[achievement], "career_achievement"))
    rows.sort(key=lambda row: (-_to_float(row["point"]), -_to_float(row["credit"]), row["index"]))
    selected = rows[:3]
    while len(selected) < 3:
        selected.append({
            "category": "진로선택 부족",
            "subject": f"부족 진로선택 {len(selected) + 1}",
            "credit": 0.0,
            "converted_grade": "missing",
            "point": 0.0,
            "source": "official_missing_career_zero",
        })
    return selected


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


def _regular_score(rows: List[Dict[str, Any]]) -> float:
    credits = sum(_to_float(row.get("credit"), 0.0) for row in rows)
    if credits <= 0:
        return 0.0
    return _round(sum(_to_float(row["point"]) * _to_float(row["credit"]) for row in rows) / credits)


def _record_score(
    transcript: List[SubjectRecord],
    career_scale: float = 1.0,
    attendance_score: float | None = None,
) -> Tuple[float, float | None, List[Dict[str, Any]]]:
    regular = _regular_rows(transcript)
    career = _career_rows(transcript)
    regular_score = _regular_score(regular)
    career_score = _round((sum(_to_float(row["point"]) for row in career) / 3.0) * career_scale)
    attendance_component = 0.0 if attendance_score is None else attendance_score
    selected = regular + career
    summary = f"기본450 + 공통/일반 {regular_score:.2f} + 진로 {career_score:.2f}"
    if attendance_score is not None:
        summary += f" + 출결 {attendance_component:.2f}"
    selected.append({
        "category": "학생부",
        "subject": summary,
        "point": _round(450.0 + regular_score + career_score + attendance_component),
        "source": "official_record_formula",
    })
    grade_terms = [(_to_float(row["converted_grade"]), _to_float(row["credit"], 1.0)) for row in regular]
    avg_grade = _round(sum(g * c for g, c in grade_terms) / sum(c for _, c in grade_terms), "0.001") if grade_terms else None
    return _round(450.0 + regular_score + career_score + attendance_component), avg_grade, selected


def _absence_days(attendance: Dict[str, Any]) -> float:
    for key in ("unexcused_absence_days", "unexcused_absence", "absence_days", "결석일수"):
        if attendance.get(key) not in (None, ""):
            return max(0.0, min(10.0, _to_float(attendance.get(key))))
    return 0.0


def _attendance_score(attendance: Dict[str, Any]) -> float:
    return _round(max(0.0, 5.0 - (_absence_days(attendance) / 2.0)))


def _practical_from_scores(attendance: Dict[str, Any], full_score: float, subtrack: str) -> float:
    if full_score <= 0:
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(425.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        raw = sum(_to_float(score) for score in scores)
        converted = raw * 0.75 if "일반실기" in subtrack else raw
        return min(full_score, max(425.0, 425.0 + converted))
    if isinstance(scores, dict):
        raw = sum(_to_float(score) for score in scores.values())
        converted = raw * 0.75 if "일반실기" in subtrack else raw
        return min(full_score, max(425.0, 425.0 + converted))
    return full_score


def _violence(attendance: Dict[str, Any]) -> Tuple[float, bool]:
    measure = _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))
    if measure in {8, 9}:
        return 0.0, True
    if 1 <= measure <= 7:
        return float(measure * 5), False
    return 0.0, False


def _subtrack(row: Dict[str, Any], attendance: Dict[str, Any]) -> str:
    explicit = attendance.get("chosun_practical_subtrack", row.get("practical_subtrack", "") or "")
    if explicit:
        return str(explicit).strip()
    try:
        raw = json.loads(str(row.get("raw_json") or "{}"))
    except json.JSONDecodeError:
        raw = {}
    return str(raw.get("practical_subtrack", "") or "").strip()


def calc_chosun_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    department = str(row.get("department", "") or "")
    track = str(row.get("admission_track", "") or "")
    subtrack = _subtrack(row, attendance)
    if track in {"학생부종합 면접", "학생부종합 서류"}:
        return FormulaResult(
            "non_calculation_track",
            UNIVERSITY,
            department,
            track,
            None,
            None,
            None,
            None,
            None,
            [],
            NON_CALC_KEY,
            _evidence(),
            ["학생부종합 면접/서류전형은 서류·면접 정성평가라 정량 교과점수 자동 산출 대상이 아님"],
        )
    if department == "스포츠산업학과" and track == "실기" and not subtrack:
        return FormulaResult(
            "chosun_official_subtrack_required",
            UNIVERSITY,
            department,
            track,
            None,
            500.0,
            500.0,
            None,
            None,
            [],
            FORMULA_KEY,
            _evidence(),
            ["공식요강은 스포츠산업학과 실기전형을 일반실기 11명, 테니스 2명으로 분리하므로 단일 DB row 자동계산 금지"],
        )
    record_full, practical_full = TARGET_ROWS.get((department, track), (None, None))
    if record_full is None:
        if department == "스포츠산업학과" and track == "실기":
            record_full, practical_full = 500.0, 500.0
        else:
            return FormulaResult("missing_plugin", UNIVERSITY, department, track, None, None, None, None, None, [], FORMULA_KEY, _evidence(), ["조선대 공식 산식 대상 row 외 전형"])
    record, avg_grade, selected = _record_score(
        transcript,
        career_scale=1.0,
        attendance_score=None,
    )
    practical = _practical_from_scores(attendance, practical_full, subtrack or "일반실기")
    deduction, ineligible = _violence(attendance)
    if ineligible:
        return FormulaResult("chosun_school_violence_ineligible", UNIVERSITY, department, track, None, record_full, practical_full, None, avg_grade, selected, FORMULA_KEY, _evidence(), ["학교폭력 8~9호는 부적격 처리"])
    if deduction:
        selected.append({"category": "학교폭력", "subject": "처분 호수별 총점 감점", "point": -deduction, "source": "official_school_violence"})
    total = _round(record + practical - deduction)
    return FormulaResult("ready", UNIVERSITY, department, track, record, record_full, practical_full, total, avg_grade, selected, FORMULA_KEY, _evidence(), [])


def _evidence() -> List[str]:
    return [
        f"조선대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"입학처 공식 PDF SHA256 {PDF_SHA256}",
        "p.7: 스포츠산업학과 학생부교과 일반 4명, 실기전형 13명",
        "p.46: 스포츠산업학과 실기전형은 일반실기 11명, 테니스 2명으로 분리",
        "p.46/p.59: 실기전형 학생부 기본450 + 공통/일반 40 + 진로 10 + 실기 60%(500~425), 출결 미반영",
        "p.59-p.60: 국내고 반영교과 국어·수학·영어·사회·과학·한국사, 3학년 1학기까지, 공통/일반 1등급40~9등급0",
        "p.60: 진로선택 A=10, B=8, C=6, 부족 과목 0점",
        "p.59: 출석환산은 실기/실적 특기자전형에만 적용하며 실기전형은 출결 미반영",
        "p.60: 학교폭력 1~7호는 높은 처분 호수 기준 5점 단위 감점, 8~9호 부적격",
        "p.49: 일반실기 윗몸일으키기 30, 제자리멀리뛰기 35, Z자 달리기 35 합산 x0.75",
        "p.49: 테니스 포핸드/발리/백핸드/스매시/서브 기술 37.5, 단식게임 경기력 37.5",
    ]
