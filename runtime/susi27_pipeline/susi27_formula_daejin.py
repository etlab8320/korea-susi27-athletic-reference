from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "대진대학교"
PDF_PATH = "source_files/pdfs_official/대진대학교/2027_대진대학교_수시모집요강.pdf"
FORMULA_KEY = "DAEJIN_2027_OFFICIAL_TOP18_RECORD_ONLY_OR_RECORD200_PRACTICAL800"
NO_RECRUITMENT_KEY = "DAEJIN_2027_NO_RECRUITMENT_ROW"
TRACK_FULL_SCORES = {
    "실기우수자": (200.0, 800.0),
    "기초생활": (1000.0, 0.0),
    "농어촌": (1000.0, 0.0),
}
CAREER_GRADES = {"A": 1, "B": 2, "C": 4}
GRADE_POINT_BANDS = [
    (1.000, 1.400, 100.00), (1.401, 1.700, 99.25), (1.701, 2.000, 98.50),
    (2.001, 2.250, 97.75), (2.251, 2.500, 97.00), (2.501, 2.750, 96.25),
    (2.751, 3.000, 95.50), (3.001, 3.250, 94.75), (3.251, 3.500, 94.00),
    (3.501, 3.750, 93.25), (3.751, 4.000, 92.50), (4.001, 4.200, 91.75),
    (4.201, 4.400, 91.00), (4.401, 4.600, 90.25), (4.601, 4.800, 89.50),
    (4.801, 5.000, 88.75), (5.001, 5.200, 88.00), (5.201, 5.400, 87.25),
    (5.401, 5.600, 86.50), (5.601, 5.800, 85.75), (5.801, 6.000, 85.00),
    (6.001, 6.250, 84.25), (6.251, 6.500, 83.50), (6.501, 6.750, 82.75),
    (6.751, 7.000, 80.00), (7.001, 7.500, 75.00), (7.501, 8.000, 70.00),
    (8.001, 8.500, 65.00), (8.501, 8.999, 60.00), (9.000, 9.000, 0.00),
]


def _round(value: float, places: str = "0.001") -> float:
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
    if grade not in {1, 2, 3} or semester not in {1, 2}:
        return False
    return not (grade == 3 and semester > 1)


def _category(subject: SubjectRecord) -> str:
    category = normalize_category(str(subject.category or ""))
    if category == "한국사":
        return "사회"
    return category


def _converted_grade(subject: SubjectRecord) -> Tuple[int | None, str]:
    rank_grade = _to_int(subject.rank_grade, -1)
    if 1 <= rank_grade <= 9:
        return rank_grade, "rank_grade"
    achievement = str(subject.achievement or "").strip().upper()
    if achievement in CAREER_GRADES:
        return CAREER_GRADES[achievement], "career_achievement"
    return None, "missing_grade"


def _candidate_subjects(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        category = _category(subject)
        if not _within_limit(subject) or category not in {"국어", "영어", "수학", "사회", "과학"}:
            continue
        converted, source = _converted_grade(subject)
        if converted is None:
            continue
        rows.append({
            "index": index,
            "grade": _to_int(subject.grade),
            "semester": _to_int(subject.semester),
            "category": category,
            "subject": str(subject.subject or ""),
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": converted,
            "source": source,
        })
    rows.sort(key=lambda row: (row["converted_grade"], -row["credit"], row["index"]))
    selected: List[Dict[str, Any]] = []
    career_count = 0
    for row in rows:
        if row["source"] == "career_achievement":
            if career_count >= 8:
                continue
            career_count += 1
        selected.append(row)
        if len(selected) == 18:
            break
    while len(selected) < 18:
        selected.append({
            "category": "부족과목",
            "subject": f"부족과목 {len(selected) + 1}",
            "credit": 1.0,
            "converted_grade": 9,
            "source": "official_missing_subject_grade9",
        })
    return selected


def _average_grade(selected: List[Dict[str, Any]]) -> float:
    credits = sum(_to_float(row.get("credit"), 0.0) for row in selected)
    if credits <= 0:
        return 9.0
    total = sum(_to_float(row["converted_grade"]) * _to_float(row.get("credit"), 0.0) for row in selected)
    return _round(total / credits)


def _grade_point(avg_grade: float) -> float:
    for low, high, point in GRADE_POINT_BANDS:
        if low <= avg_grade <= high:
            return point
    return 0.0 if avg_grade >= 9 else 100.0


def _practical_score(attendance: Dict[str, Any], full_score: float) -> float:
    if full_score <= 0:
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        return min(full_score, max(0.0, sum(_to_float(score) for score in scores)))
    return full_score


def _school_violence(attendance: Dict[str, Any], total_full_score: float) -> Tuple[float, bool]:
    measure = _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))
    if measure in {8, 9}:
        return 0.0, True
    rates = {1: 0.01, 2: 0.02, 3: 0.03, 4: 0.05, 5: 0.05, 6: 0.10, 7: 0.10}
    return _round(total_full_score * rates.get(measure, 0.0), "0.01"), False


def calc_daejin_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    track = str(row.get("admission_track", "") or "")
    try:
        score_logic = json.loads(row.get("score_logic_json") or "{}")
    except (TypeError, ValueError):
        score_logic = {}
    if (
        str(row.get("quota", "") or "").strip() == "0"
        or str(row.get("university_id", "")) == "150"
        or score_logic.get("calculation_scope") == "no_recruitment_row"
    ):
        return FormulaResult(
            "non_calculation_track",
            UNIVERSITY,
            row.get("department", ""),
            track,
            None,
            None,
            None,
            None,
            None,
            [],
            NO_RECRUITMENT_KEY,
            _evidence() + ["p.34: 농어촌학생전형 모집단위표에 스포츠건강과학과 없음, DB 정원 0"],
            ["공식 모집요강에 해당 모집단위/전형 모집인원이 없어 자동 산출 금지"],
        )
    record_full, practical_full = TRACK_FULL_SCORES.get(track, (None, None))
    if record_full is None:
        return FormulaResult("missing_plugin", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [PDF_PATH], ["지원하지 않는 전형명"])

    selected = _candidate_subjects(transcript)
    avg_grade = _average_grade(selected)
    grade_point = _grade_point(avg_grade)
    record_score = _round(grade_point * (record_full / 100.0), "0.01")
    practical_score = _practical_score(attendance, practical_full)
    deduction, ineligible = _school_violence(attendance, record_full + practical_full)
    if ineligible:
        return FormulaResult("daejin_school_violence_ineligible", UNIVERSITY, row.get("department", ""), track, None, record_full, practical_full, None, avg_grade, selected, FORMULA_KEY, _evidence(), ["학교폭력 8호 또는 9호는 부적격(불합격)"])

    total = _round(record_score + practical_score - deduction, "0.01")
    selected_summary = list(selected)
    selected_summary.append({"category": "교과", "subject": f"상위 18과목 평균등급 {avg_grade:.3f}, 등급점수 {grade_point:.2f}", "point": record_score})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "전형 총점 기준 감점률 적용", "point": -deduction})
    return FormulaResult("ready", UNIVERSITY, row.get("department", ""), track, record_score, record_full, practical_full, total, avg_grade, selected_summary, FORMULA_KEY, _evidence(), [])


def _evidence() -> List[str]:
    return [
        f"대진대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "입학처 자료실 모집요강 게시글 10282, 2026-05-29, 첨부 PDF SHA256 7b056f3f4d7f9bc78f7e75803599ca885f4b4e9944ba4c22d65a54c756c8578c",
        "p.32: 스포츠건강과학과 실기우수자 25명, 학생부(교과) 20%(200점) + 실기 80%(800점)",
        "p.34: 농어촌학생 모집단위 표에 스포츠건강과학과 없음",
        "p.39: 기초생활수급권자 및 차상위계층 스포츠건강과학과 2명, 학생부(교과) 100%(1000점)",
        "p.46: 1·2·3학년 1학기 100%, 교과성적 100%, 비교과 제외",
        "p.46: 국어·영어·수학·사회(역사/도덕 포함)·한국사·과학 중 상위 18개 과목, 진로선택 최대 8과목, 부족과목은 1단위 9등급",
        "p.47: 석차등급평균 등급점수표 30단계, 반영점수는 등급점수 × 반영비율 배수",
        "p.52-p.53: 스포츠건강과학과 실기 제자리멀리뛰기 270점, 앉아윗몸앞으로굽히기 270점, 10m왕복달리기 260점, 총 800점",
        "p.2: 학교폭력 조치사항 1호 1%, 2호 2%, 3호 3%, 4~5호 5%, 6~7호 10%, 8~9호 부적격",
    ]
