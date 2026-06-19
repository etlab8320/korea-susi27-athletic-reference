from __future__ import annotations

from math import floor
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "서경대학교"
FORMULA_KEY = "SEOKYEONG_2027_SPORTSTECH_RECORD200_PRACTICAL800"
PDF_PATH = "source_files/pdfs_official/서경대학교/2027_서경대학교_수시모집요강.pdf"
PDF_SHA256 = "3d107b9d55a73b7d33d3b1e7b5597751d8a4b3bc402c93f3f43c52835f6867bc"
GRADE_POINTS = {1: 100.0, 2: 99.0, 3: 98.0, 4: 97.0, 5: 96.0, 6: 95.0, 7: 90.0, 8: 80.0, 9: 60.0}
RECORD_GROUPS = ("국어", "영어", "수학", "사회")


def calc_seokyeong_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    selected, record_score, average_grade, warnings = _record_score(transcript, attendance, normalize_category)
    practical = _practical_score(attendance)
    violence_deduction, measures = _school_violence(attendance)
    if measures:
        selected.append({
            "category": "학교폭력",
            "subject": f"조치사항 {measures} 최종환산점수 감점",
            "point": -violence_deduction,
            "source": "official_school_violence_cumulative",
        })
    total = _truncate4(record_score + practical - violence_deduction)
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        200.0,
        practical,
        total,
        average_grade,
        selected,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _record_score(
    transcript: List[Any],
    attendance: Dict[str, Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float, float | None, List[str]]:
    practical = _practical_score(attendance)
    if attendance.get("comparative_record") or not transcript:
        record = _truncate4(practical / 8.0 * 2.0)
        return ([{
            "category": "비교내신",
            "subject": "실기성적에 따른 학생부 교과점수 환산",
            "point": record,
            "source": "official_comparative_record",
        }], record, None, [])

    by_group: Dict[str, List[Dict[str, Any]]] = {group: [] for group in RECORD_GROUPS}
    warnings: List[str] = []
    for item in transcript:
        if (int(item.grade), int(item.semester)) > (3, 1):
            continue
        group = normalize_category(item.category)
        if group not in by_group:
            continue
        if item.rank_grade is None:
            if item.achievement:
                warnings.append(f"진로/성취 과목 미반영: {item.grade}-{item.semester} {item.subject}({item.achievement})")
            continue
        grade = int(item.rank_grade)
        if grade not in GRADE_POINTS:
            continue
        by_group[group].append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(item.credit or 1),
            "converted_grade": grade,
            "point": GRADE_POINTS[grade],
            "source": "rank_grade_top3_by_group",
        })

    selected: List[Dict[str, Any]] = []
    weighted_grade_sum = 0.0
    weighted_credit_sum = 0.0
    subtotal = 0.0
    for group in RECORD_GROUPS:
        candidates = sorted(by_group[group], key=lambda x: (-x["point"], -x["credit"], str(x["subject"])))[:3]
        if not candidates:
            selected.append({"category": group, "subject": "반영과목 없음", "point": 0.0, "source": "official_empty_group_zero"})
            continue
        credit_sum = sum(item["credit"] for item in candidates)
        group_point = sum(item["point"] * item["credit"] for item in candidates) / credit_sum
        subtotal += group_point * 0.25
        for item in candidates:
            item["group_weight_percent"] = 25
            selected.append(item)
            weighted_grade_sum += item["converted_grade"] * item["credit"]
            weighted_credit_sum += item["credit"]
    record_score = _truncate4(subtotal * 2.0)
    average = None if weighted_credit_sum <= 0 else round(weighted_grade_sum / weighted_credit_sum, 6)
    return selected, record_score, average, warnings


def _practical_score(attendance: Dict[str, Any]) -> float:
    for key in ("stage2_practical_score", "sports_analysis_score", "practical_score"):
        if attendance.get(key) not in (None, ""):
            return _truncate4(min(800.0, max(0.0, float(attendance[key]))))
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    return 800.0


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, List[int]]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    deduction = sum(50.0 for measure in measures if measure >= 4)
    return deduction, measures


def _truncate4(value: float) -> float:
    return floor(float(value) * 10000.0) / 10000.0


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "p.4: 스포츠앤테크놀로지학과 실기우수자 30명",
        "p.13: 실기우수자 스포츠앤테크놀로지학과 1단계 실기 100%, 2단계 학생부 교과 20% + 실기고사 80%, 수능최저 없음",
        "p.14: 단계별 모집단위 선발비율 스포츠앤테크놀로지학과 400%",
        "p.14/p.42: 실기우수자 반영교과 국어/영어/수학/사회 각 25%, 각 상위 3과목; 한국사/과학 미반영",
        "p.42: 교과성적만 반영, 3학년 1학기까지, 학년별 비율 없음, 과학탐구실험/진로선택/전문교과 제외, 석차등급점수 1=100 ... 9=60",
        "p.43: 학교생활기록부 성적이 없는 실기우수자는 실기성적에 따른 비교내신 적용",
        "p.20: 스포츠앤테크놀로지학과 1단계 과목측정 1,000점, 2단계 스포츠분야 분석 및 질의응답 800점",
        "p.44: 학교폭력 1~3호 감점 없음, 4~9호 50점 감점, 건수에 따라 누적 감점",
    ]
