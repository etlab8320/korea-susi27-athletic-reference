from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "한국해양대학교"
PDF_PATH = "source_files/pdfs_official/한국해양대학교/2027_한국해양대학교_수시모집요강.pdf"
FORMULA_KEY = "KMOU_2027_OFFICIAL_ARTSPORT_RECORD600_PRACTICAL400"
ALLOWED_TRACKS = {"교과성적우수자", "기회균형", "농어촌", "특성화고교"}
CAREER_GRADES = {"A": 1, "B": 4, "C": 7}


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


def _before_3_2(subject: SubjectRecord) -> bool:
    return (_to_int(subject.grade), _to_int(subject.semester)) <= (3, 2)


def _group(subject: SubjectRecord) -> str:
    normalized = normalize_category(str(subject.category or ""))
    if normalized == "한국사":
        return "사회"
    return normalized


def _regular_rows(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        group = _group(subject)
        grade = _to_int(subject.rank_grade, -1)
        if not _before_3_2(subject) or group not in {"국어", "영어", "수학", "사회"}:
            continue
        if grade < 1 or grade > 9:
            continue
        rows.append({
            "index": index,
            "grade": _to_int(subject.grade),
            "semester": _to_int(subject.semester),
            "category": group,
            "subject": str(subject.subject or ""),
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": grade,
            "source": "rank_grade",
        })
    return rows


def _career_rows(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        group = _group(subject)
        achievement = str(subject.achievement or "").strip().upper()
        if not _before_3_2(subject) or group not in {"국어", "영어", "수학", "사회"}:
            continue
        if achievement not in CAREER_GRADES:
            continue
        rows.append({
            "index": index,
            "grade": _to_int(subject.grade),
            "semester": _to_int(subject.semester),
            "category": group,
            "subject": str(subject.subject or ""),
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": CAREER_GRADES[achievement],
            "achievement": achievement,
            "source": "career_achievement_top3",
        })
    return sorted(rows, key=lambda row: (row["converted_grade"], -row["credit"], row["subject"]))[:3]


def _selected_subjects(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    return _regular_rows(transcript) + _career_rows(transcript)


def _average_grade(selected: List[Dict[str, Any]]) -> float:
    credits = sum(_to_float(row.get("credit"), 0.0) for row in selected)
    if credits <= 0:
        return 0.0
    weighted = sum(_to_float(row.get("converted_grade")) * _to_float(row.get("credit"), 0.0) for row in selected)
    return weighted / credits


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return min(400.0, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        return min(400.0, max(0.0, sum(_to_float(score) for score in scores)))
    return 400.0


def _violence_deduction(attendance: Dict[str, Any]) -> float:
    measure = _to_int(attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0)))
    if 1 <= measure <= 3:
        return 30.0
    if 4 <= measure <= 7:
        return 50.0
    if measure == 8:
        return 70.0
    if measure >= 9:
        return 100.0
    return 0.0


def calc_kmou_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    track = str(row.get("admission_track", "") or "")
    if track not in ALLOWED_TRACKS:
        return FormulaResult("missing_plugin", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, [], FORMULA_KEY, [PDF_PATH], ["지원하지 않는 전형명"])

    selected = _selected_subjects(transcript)
    avg_grade = _average_grade(selected)
    if avg_grade <= 0:
        return FormulaResult("missing_plugin", UNIVERSITY, row.get("department", ""), track, None, None, None, None, None, selected, FORMULA_KEY, [PDF_PATH], ["반영 가능한 교과 과목 없음"])

    student_1000 = 800.0 + (200.0 * (1.0 - ((avg_grade - 1.0) / 8.0)))
    record_score = _round(student_1000 * 0.6)
    practical = _practical_score(attendance)
    deduction = _violence_deduction(attendance)
    total = _round(record_score + practical - deduction)
    selected_summary = list(selected)
    selected_summary.append({"category": "교과", "subject": f"평균등급 {avg_grade:.5f}, 1000점 환산 {student_1000:.5f}", "point": record_score})
    if deduction:
        selected_summary.append({"category": "학교폭력", "subject": "전형총점 감점", "point": -deduction})

    evidence = [
        f"한국해양대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "입학본부 공지 2026-05-29: 2027학년도 신입생 수시 모집요강 첨부 PDF SHA256 d22b1e53ee42d4b7521499dfb034d307e169dbff36341782c6512b2fa9587234",
        "p.11: 해양스포츠과학과 예체능계 교과성적우수자 학생부 600점 + 실기 400점",
        "p.18/p.20/p.21: 농어촌학생·특성화고교졸업자·기회균형선발 예체능계도 학생부 600점 + 실기 400점",
        "p.11: 실기고사 60M 달리기 200점 + 제자리멀리뛰기 200점, 세부 요강은 2026년 8월 말 공지 예정",
        "p.27-p.28: 예체능계 1000점 학생부를 600점으로 환산, 국어·영어·수학·사회(한국사 포함) 전 과목, 진로선택 상위 3과목 A=1/B=4/C=7",
        "p.28: 학생부 산식 800 + {200 × (1 - (평균등급 - 1) / 8)}",
        "p.29: 학교폭력 1~3호 30점, 4~7호 50점, 8호 70점, 9호 100점 감점",
    ]
    return FormulaResult("ready", UNIVERSITY, row.get("department", ""), track, record_score, 600.0, 400.0, total, _round(avg_grade), selected_summary, FORMULA_KEY, evidence, ["세부 실기 채점표는 모집요강 본문상 2026년 8월 말 별도 공지 예정"])
