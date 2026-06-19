from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "제주대학교"
PDF_PATH = "source_files/pdfs_official/제주대학교/2027_제주대학교_수시모집요강.pdf"
FORMULA_KEY = "JEJU_2027_OFFICIAL_COURSE_GROUPS_PRACTICAL"
NOT_IN_GUIDE_KEY = "JEJU_2027_NOT_IN_OFFICIAL_GUIDE"
PDF_SHA256 = "ed4f8103a7b2dd2e27e53a1f78743b3e10f8023fc2b6c8fd15ddd041d922b9d3"
STANDARD_POINTS = {1: 1000.0, 2: 980.0, 3: 960.0, 4: 940.0, 5: 920.0, 6: 900.0, 7: 880.0, 8: 860.0, 9: 840.0}
CAREER_POINTS = {"A": 1000.0, "B": 970.0, "C": 940.0}
TRACKS = {
    ("스포츠과학과", "지역인재"): (900.0, 100.0),
    ("체육교육과", "지역인재"): (850.0, 150.0),
}
COMMON_SUBJECTS = {"국어", "수학", "영어", "한국사", "통합사회", "통합과학", "과학탐구실험"}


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


def _flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "y", "yes", "o", "on"}


def _is_graduate(attendance: Dict[str, Any]) -> bool:
    if attendance.get("is_graduate") not in (None, ""):
        return _flag(attendance.get("is_graduate"))
    status = str(attendance.get("graduation_status", "") or "").lower()
    return status in {"graduate", "graduated", "졸업", "졸업자"}


def _is_legacy(attendance: Dict[str, Any]) -> bool:
    if attendance.get("legacy_2021_or_before") not in (None, ""):
        return _flag(attendance.get("legacy_2021_or_before"))
    year = _to_int(attendance.get("graduation_year"), 0)
    return 0 < year <= 2021


def _within_limit(subject: SubjectRecord, attendance: Dict[str, Any]) -> bool:
    grade = _to_int(getattr(subject, "grade", 0))
    semester = _to_int(getattr(subject, "semester", 0))
    if grade not in {1, 2, 3} or semester not in {1, 2}:
        return False
    return not (grade == 3 and semester > (2 if _is_graduate(attendance) else 1))


def _category(subject: SubjectRecord) -> str:
    return normalize_category(str(getattr(subject, "category", "") or ""))


def _course_kind(subject: SubjectRecord) -> str:
    explicit = str(getattr(subject, "course_type", "") or getattr(subject, "교과구분", "") or "").strip()
    if "진로" in explicit:
        return "career"
    if "공통" in explicit:
        return "common"
    if "일반" in explicit:
        return "general"
    if getattr(subject, "rank_grade", None) in (None, ""):
        return "career" if str(getattr(subject, "achievement", "") or "").upper() in CAREER_POINTS else "ignore"
    name = str(getattr(subject, "subject", "") or "").replace(" ", "")
    if _to_int(getattr(subject, "grade", 0)) == 1 or name in {s.replace(" ", "") for s in COMMON_SUBJECTS}:
        return "common"
    return "general"


def _reflected_current(subject: SubjectRecord) -> bool:
    return _category(subject) in {"국어", "수학", "영어", "사회", "과학"}


def _point_average(rows: List[Dict[str, Any]]) -> float:
    credits = sum(_to_float(row.get("credit"), 0.0) for row in rows)
    if credits <= 0:
        return 0.0
    return _round(sum(_to_float(row.get("point"), 0.0) * _to_float(row.get("credit"), 0.0) for row in rows) / credits)


def _current_buckets(transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    buckets = {"common": [], "general": [], "career": []}
    for index, subject in enumerate(transcript):
        if not _within_limit(subject, attendance) or not _reflected_current(subject):
            continue
        kind = _course_kind(subject)
        if kind == "career":
            achievement = str(getattr(subject, "achievement", "") or "").strip().upper()
            point = CAREER_POINTS.get(achievement)
            if point is None:
                continue
            row = _subject_summary(subject, index, point, achievement, "career_achievement")
            buckets["career"].append(row)
            continue
        rank_grade = _to_int(getattr(subject, "rank_grade", None), -1)
        if kind in {"common", "general"} and 1 <= rank_grade <= 9:
            buckets[kind].append(_subject_summary(subject, index, STANDARD_POINTS[rank_grade], rank_grade, "rank_grade"))
    buckets["career"] = sorted(buckets["career"], key=lambda row: (-_to_float(row["point"]), -_to_float(row["credit"]), row["index"]))[:3]
    return buckets


def _subject_summary(subject: SubjectRecord, index: int, point: float, converted: Any, source: str) -> Dict[str, Any]:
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


def _current_weights(buckets: Dict[str, List[Dict[str, Any]]]) -> Dict[str, float]:
    has_common = bool(buckets["common"])
    has_general = bool(buckets["general"])
    has_career = bool(buckets["career"])
    if has_common and has_general:
        return {"common": 0.30, "general": 0.70}
    if has_general and has_career:
        return {"general": 0.70, "career": 0.30}
    if has_common and has_career:
        return {"common": 0.70, "career": 0.30}
    if has_common:
        return {"common": 1.0}
    if has_general:
        return {"general": 1.0}
    if has_career:
        return {"career": 1.0}
    return {}


def _current_record(transcript: List[SubjectRecord], attendance: Dict[str, Any], full_score: float) -> Tuple[float, float, List[Dict[str, Any]]]:
    buckets = _current_buckets(transcript, attendance)
    weights = _current_weights(buckets)
    if not weights:
        selected = [{"category": "학생부", "subject": "반영 가능한 과목 없음", "credit": 0, "converted_grade": 9, "point": 840.0, "source": "official_no_reflected_subject_fallback"}]
        return _round(840.0 * full_score / 1000.0), 9.0, selected
    selected: List[Dict[str, Any]] = []
    base_score = 0.0
    grade_terms: List[Tuple[float, float]] = []
    for kind, weight in weights.items():
        rows = buckets[kind]
        group_score = _point_average(rows)
        base_score += group_score * weight
        selected.extend(rows)
        selected.append({"category": "교과군", "subject": f"{kind} {group_score:.2f}점 x {weight:.2f}", "point": _round(group_score * weight), "source": "official_course_group_weight"})
        for row in rows:
            if isinstance(row.get("converted_grade"), int):
                grade_terms.append((_to_float(row["converted_grade"]), _to_float(row["credit"], 1.0)))
    avg_grade = _round(sum(g * c for g, c in grade_terms) / sum(c for _, c in grade_terms), "0.001") if grade_terms else None
    return _round(base_score * full_score / 1000.0), avg_grade, selected


def _legacy_reflected(subject: SubjectRecord) -> bool:
    category = _category(subject)
    grade = _to_int(getattr(subject, "grade", 0))
    if grade == 1:
        return category in {"국어", "수학", "영어", "사회", "과학"}
    return category in {"국어", "수학", "영어", "사회"}


def _year_weights(years: set[int]) -> Dict[int, float]:
    if years == {1, 2, 3}:
        return {1: 0.30, 2: 0.35, 3: 0.35}
    if years == {2, 3}:
        return {2: 0.50, 3: 0.50}
    if years == {1, 3}:
        return {1: 0.40, 3: 0.60}
    if years == {1, 2}:
        return {1: 0.40, 2: 0.60}
    if len(years) == 1:
        return {next(iter(years)): 1.0}
    return {}


def _legacy_record(transcript: List[SubjectRecord], attendance: Dict[str, Any], full_score: float) -> Tuple[float, float, List[Dict[str, Any]]]:
    by_year: Dict[int, List[Dict[str, Any]]] = {}
    selected: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_limit(subject, attendance) or not _legacy_reflected(subject):
            continue
        rank_grade = _to_int(getattr(subject, "rank_grade", None), -1)
        if 1 <= rank_grade <= 9:
            row = _subject_summary(subject, index, STANDARD_POINTS[rank_grade], rank_grade, "legacy_rank_grade")
            by_year.setdefault(row["grade"], []).append(row)
    weights = _year_weights(set(by_year))
    if not weights:
        return _round(840.0 * full_score / 1000.0), 9.0, [{"category": "학생부", "subject": "반영 가능한 학년 성적 없음", "point": 840.0, "source": "official_no_reflected_year_fallback"}]
    base_score = 0.0
    grade_terms: List[Tuple[float, float]] = []
    for year, weight in weights.items():
        rows = by_year[year]
        group_score = _point_average(rows)
        base_score += group_score * weight
        selected.extend(rows)
        selected.append({"category": "학년", "subject": f"{year}학년 {group_score:.2f}점 x {weight:.2f}", "point": _round(group_score * weight), "source": "official_year_weight"})
        for row in rows:
            grade_terms.append((_to_float(row["converted_grade"]), _to_float(row["credit"], 1.0)))
    avg_grade = _round(sum(g * c for g, c in grade_terms) / sum(c for _, c in grade_terms), "0.001")
    return _round(base_score * full_score / 1000.0), avg_grade, selected


def _event_scores(department: str, scores: Any) -> float | None:
    if not isinstance(scores, dict):
        return None
    if "체육교육과" in department:
        total = 0.0
        matched = False
        for key, value in scores.items():
            name = str(key)
            if "왕복" in name or "윗몸" in name or "농구" in name:
                total += _to_float(value)
                matched = True
        return total if matched else None

    total = 0.0
    matched = False
    for key, value in scores.items():
        name = str(key)
        score = _to_float(value)
        if "턱걸이" in name or "오래매달리기" in name:
            total += score * 2.0
            matched = True
        elif "윗몸" in name:
            total += score * 1.5
            matched = True
        elif "높이" in name:
            total += score * 1.5
            matched = True
        elif "왕복" in name or "농구" in name:
            total += score
            matched = True
    return total if matched else None


def _practical_score(department: str, attendance: Dict[str, Any], full_score: float) -> float:
    if attendance.get("practical_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        return min(full_score, max(0.0, sum(_to_float(score) for score in scores)))
    total = _event_scores(department, scores)
    if total is not None:
        return min(full_score, max(0.0, total))
    return full_score


def _violence(attendance: Dict[str, Any]) -> Tuple[float, bool]:
    raw = attendance.get("school_violence_measures", attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))
    if isinstance(raw, list):
        measures = [_to_int(value) for value in raw if _to_int(value) > 0]
        measure = max(measures) if measures else 0
    elif isinstance(raw, str) and "," in raw:
        measures = [_to_int(value) for value in raw.split(",") if _to_int(value) > 0]
        measure = max(measures) if measures else 0
    else:
        measure = _to_int(raw)
    if measure in {8, 9}:
        return 0.0, True
    if measure in {6, 7}:
        return 100.0, False
    if measure in {4, 5}:
        return 50.0, False
    if measure in {1, 2, 3}:
        return 20.0, False
    return 0.0, False


def calc_jeju_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    department = str(row.get("department", "") or "")
    track = str(row.get("admission_track", "") or "")
    if row.get("source_status") == "not_in_2027_official_guide":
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
            NOT_IN_GUIDE_KEY,
            [
                f"제주대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
                "p.3 모집단위 및 모집인원: 체육교육과는 학생부교과 지역인재 3명, 실기/실적 체육특기자 3명만 모집",
                "p.59 실기/실적(일반학생): 전형은 존재하지만 체육교육과 모집 행은 없음",
            ],
            ["공식 2027 수시모집요강 모집표에 해당 모집단위/전형 조합이 없어 자동 산출 금지"],
        )
    full_scores = TRACKS.get((department, track))
    if full_scores is None:
        return FormulaResult("missing_plugin", UNIVERSITY, department, track, None, None, None, None, None, [], FORMULA_KEY, _evidence(), ["제주대 공식 산식 대상 체육계열 3개 row 외 전형"])
    record_full, practical_full = full_scores
    if _is_legacy(attendance):
        record, avg_grade, selected = _legacy_record(transcript, attendance, record_full)
    else:
        record, avg_grade, selected = _current_record(transcript, attendance, record_full)
    practical = _practical_score(department, attendance, practical_full)
    if attendance.get("practical_absent"):
        return FormulaResult("jeju_practical_absent_ineligible", UNIVERSITY, department, track, None, record_full, practical_full, None, avg_grade, selected, FORMULA_KEY, _evidence(), ["체육교육과·스포츠과학과 실기고사 미응시자는 불합격"])
    deduction, ineligible = _violence(attendance)
    if ineligible:
        return FormulaResult("jeju_school_violence_ineligible", UNIVERSITY, department, track, None, record_full, practical_full, None, avg_grade, selected, FORMULA_KEY, _evidence(), ["학교폭력 8~9호는 부적격 처리"])
    if deduction:
        selected.append({"category": "학교폭력", "subject": "전형총점 기준 감점", "point": -deduction, "source": "official_school_violence"})
    total = _round(record + practical - deduction)
    return FormulaResult("ready", UNIVERSITY, department, track, record, record_full, practical, total, avg_grade, selected, FORMULA_KEY, _evidence(), [])


def _evidence() -> List[str]:
    return [
        f"제주대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"입학처 공식 PDF SHA256 {PDF_SHA256}",
        "p.3: 체육교육과는 학생부교과 지역인재 3명, 실기/실적 체육특기자 3명만 모집",
        "p.11: 학생부교과 지역인재 체육교육과 학생부 850점 + 실기 150점, 스포츠과학과 학생부 900점 + 실기 100점",
        "p.12: 체육교육과 실기 20m왕복달리기, 서서 윗몸 앞으로 굽히기, 농구 각 50점",
        "p.13-p.14: 스포츠과학과 턱걸이/오래매달리기 40점, 윗몸앞으로굽히기 30점, 제자리높이뛰기 30점",
        "p.14: 스포츠과학과 총점산출은 윗몸앞으로굽히기·제자리높이뛰기 x1.5, 턱걸이/오래매달리기 x2",
        "p.67: 2022년 2월 이후 졸업자는 공통·일반선택·진로선택 교과군 반영비율 및 등급/성취도 환산표 적용",
        "p.68: 2021년 2월 이전 졸업자는 학년별 반영비율과 석차등급 환산표 적용",
        "p.74: 학교폭력 1~3호 20점, 4~5호 50점, 6~7호 100점 감점, 8~9호 부적격 처리",
    ]
