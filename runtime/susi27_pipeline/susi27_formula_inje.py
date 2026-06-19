from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "인제대학교"
PDF_PATH = "source_files/pdfs_official/인제대학교/2027_인제대학교_수시모집요강.pdf"
FORMULA_KEY = "INJE_2027_OFFICIAL_10_SUBJECT_RECORD_COMPONENTS"
CORE_GROUPS = {"국어", "수학", "영어"}
CAREER_MAP = {"A": 1, "B": 3, "C": 5}


def _round(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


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


def _before_3_1(subject: SubjectRecord) -> bool:
    return (_to_int(subject.grade), _to_int(subject.semester)) <= (3, 1)


def _group(subject: SubjectRecord) -> str:
    raw = str(subject.category or "")
    group = normalize_category(raw)
    if "역사" in raw or "도덕" in raw:
        return "사회"
    return group


def _candidate(index: int, subject: SubjectRecord, converted_grade: int, source: str) -> Dict[str, Any]:
    return {
        "index": index,
        "grade": subject.grade,
        "semester": subject.semester,
        "category": _group(subject),
        "subject": subject.subject,
        "credit": _to_float(subject.credit, 1.0),
        "converted_grade": converted_grade,
        "source": source,
    }


def _regular_candidates(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _before_3_1(subject):
            continue
        group = _group(subject)
        if group in {"체육", "예술"}:
            continue
        converted = _to_int(subject.rank_grade, -1)
        if 1 <= converted <= 9:
            rows.append(_candidate(index, subject, converted, "rank_grade"))
    return rows


def _career_candidates(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _before_3_1(subject):
            continue
        group = _group(subject)
        achievement = str(subject.achievement or "").strip().upper()
        if group in {"체육", "예술"} or group in CORE_GROUPS or achievement not in CAREER_MAP:
            continue
        rows.append(_candidate(index, subject, CAREER_MAP[achievement], "career_A1_B3_C5"))
    return rows


def _best(rows: List[Dict[str, Any]], count: int) -> List[Dict[str, Any]]:
    return sorted(rows, key=lambda row: (row["converted_grade"], -row["credit"], row["subject"], row["index"]))[:count]


def _weighted_average_grade(rows: List[Dict[str, Any]]) -> float:
    credits = sum(max(0.0, _to_float(row.get("credit"), 0.0)) for row in rows)
    if credits <= 0:
        return 9.0
    return sum(float(row["converted_grade"]) * max(0.0, _to_float(row.get("credit"), 0.0)) for row in rows) / credits


def _select_10_subjects(transcript: List[SubjectRecord]) -> Tuple[List[Dict[str, Any]], int, bool, float]:
    regular = _regular_candidates(transcript)
    selected: List[Dict[str, Any]] = []
    selected_indexes = set()
    for group in ["국어", "수학", "영어"]:
        picks = _best([row for row in regular if row["category"] == group], 2)
        selected.extend(picks)
        selected_indexes.update(row["index"] for row in picks)
    other_regular = [row for row in regular if row["index"] not in selected_indexes and row["category"] not in {"체육", "예술"}]
    other_career = _best(_career_candidates(transcript), 2)
    other_pool = other_regular + other_career
    other_selected = _best(other_pool, 4)
    selected.extend(other_selected)
    selected = selected[:10]
    is_short = len(selected) < 10
    grade_sum = sum(int(row["converted_grade"]) for row in selected)
    average_grade = _weighted_average_grade(selected)
    return selected, grade_sum, is_short, average_grade


def _component(row: Dict[str, Any]) -> Tuple[float, float, float, str]:
    track = row.get("admission_track", "")
    if track == "실기":
        return 30.0, 0.195, 70.0, "교과30 + 면접20 + 실기50"
    if track == "특성화고교":
        return 80.0, 0.52, 20.0, "교과80 + 면접20"
    return 100.0, 0.65, 0.0, "교과100"


def _other_score(row: Dict[str, Any], attendance: Dict[str, Any]) -> float:
    track = row.get("admission_track", "")
    if track == "실기":
        interview = _to_float(attendance.get("interview_score"), 20.0)
        event_scores = attendance.get("practical_event_scores")
        if isinstance(event_scores, list) and event_scores:
            practical = sum(max(0.0, _to_float(score)) for score in event_scores) * 0.1
        else:
            practical = _to_float(attendance.get("practical_score"), 50.0)
        practical = min(50.0, practical)
        return min(70.0, max(0.0, interview) + max(0.0, practical))
    if track == "특성화고교":
        return min(20.0, max(0.0, _to_float(attendance.get("interview_score"), 20.0)))
    return 0.0


def _violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get("school_violence_measures", attendance.get("school_violence_measure", ""))
    if isinstance(raw, list):
        return [_to_int(value) for value in raw if _to_int(value) > 0]
    if isinstance(raw, str) and "," in raw:
        return [_to_int(value) for value in raw.split(",") if _to_int(value) > 0]
    measure = _to_int(raw)
    return [measure] if measure > 0 else []


def _violence_rate(attendance: Dict[str, Any]) -> float:
    table = {4: 0.03, 5: 0.03, 6: 0.05, 7: 0.05, 8: 0.07, 9: 0.07}
    return sum(table.get(measure, 0.0) for measure in _violence_measures(attendance))


def calc_inje_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    record_full, coefficient, other_full, component_label = _component(row)
    selected, grade_sum, is_short, average_grade = _select_10_subjects(transcript)
    if is_short:
        average_coefficient = coefficient * 10.0
        record_score = max(record_full * 0.48, record_full - ((average_grade * average_coefficient) - average_coefficient))
    else:
        record_score = max(record_full * 0.48, record_full - ((grade_sum - 10) * coefficient))
    track = row.get("admission_track", "")
    if track == "실기" and (_flag(attendance.get("practical_absent")) or _flag(attendance.get("practical_event_absent"))):
        return FormulaResult("practical_absent_ineligible", UNIVERSITY, row.get("department", ""), track, _round(record_score), record_full, other_full, None, _round(average_grade), selected, FORMULA_KEY, [
            f"인제대학교 2027 수시모집요강 공식 입학처 PDF: {PDF_PATH}",
            "p.20: 스포츠헬스케어학부 실기고사에서 어느 한 종목이라도 결시, 불응하거나 부정행위를 한 자는 불합격",
        ], ["실기고사 종목 결시/불응/부정행위자는 불합격"])
    if track in {"실기", "특성화고교"} and _flag(attendance.get("interview_absent")):
        return FormulaResult("interview_absent_ineligible", UNIVERSITY, row.get("department", ""), track, _round(record_score), record_full, other_full, None, _round(average_grade), selected, FORMULA_KEY, [
            f"인제대학교 2027 수시모집요강 공식 입학처 PDF: {PDF_PATH}",
            "p.38: 면접고사 불참자는 불합격 처리",
        ], ["면접고사 불참자는 불합격"])
    other_score = _other_score(row, attendance)
    subtotal = record_score + other_score
    violence_rate = _violence_rate(attendance)
    total = _round(max(0.0, subtotal - (subtotal * violence_rate)))
    selected_summary = list(selected)
    selected_summary.append({"category": "교과", "subject": f"10과목 총 등급 수 {grade_sum}, {component_label}", "point": record_score})
    if other_full:
        selected_summary.append({"category": "환산", "subject": component_label.replace("교과", "").strip(" +"), "point": other_score})
    if violence_rate:
        selected_summary.append({"category": "학교폭력", "subject": "조치사항 감점률 중복 적용", "point": -_round(subtotal * violence_rate)})
    evidence = [
        f"인제대학교 2027 수시모집요강 공식 입학처 PDF: {PDF_PATH}",
        "p.31: 1학년 1학기~3학년 1학기, 국어/수학/영어 각 2과목 + 기타교과 4과목, 진로선택 기타교과 최대 2과목",
        "p.32: 특성화고교 스포츠헬스케어학부 80 - {(10과목 총 등급 수 - 10) × 0.52}",
        "p.32: 실기 스포츠헬스케어학부 30 - {(10과목 총 등급 수 - 10) × 0.195}",
        "p.32: 농어촌학생/기초생활수급권자 해당 모집단위 100 - {(10과목 총 등급 수 - 10) × 0.65}",
        "p.32: 정해진 과목수가 미달할 경우 이수단위를 고려한 전 과목 평균등급 공식 적용",
        "p.19: 실기 전형 스포츠헬스케어학부 학생부교과30 + 면접20 + 실기50",
        "p.38: 학교폭력 제4~5호 3%, 제6~7호 5%, 제8~9호 7% 감점, 서로 다른 다수 사건은 중복 적용",
    ]
    warnings = []
    if is_short:
        warnings.append("반영과목 수 미달로 원문 부족과목 공식(이수단위 고려 평균등급)을 적용")
    if other_full:
        warnings.append("practical_full_score 필드에 면접/실기 등 교과 외 만점 합계를 보관")
    return FormulaResult(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        _round(record_score),
        record_full,
        other_full,
        total,
        _round(average_grade),
        selected_summary,
        FORMULA_KEY,
        evidence,
        warnings,
    )
