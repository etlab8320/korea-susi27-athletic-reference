from __future__ import annotations

import json
from typing import Any, Dict, List


def calc_sahmyook_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    stored_rule_result: Any,
    missing_plugin_result: Any,
) -> Any:
    """삼육대 2027 공식요강 확인 범위 안전 게이트."""
    score = _json_field(row, "score_logic_json")
    uid = _uid(row)
    if score.get("calculation_readiness") == "blocked_official_grade_table_unresolved":
        return missing_plugin_result(row, "sahmyook_official_grade_table_unresolved")
    if score.get("calculation_readiness") == "blocked_missing_transcript_grade_table":
        if uid == "220":
            return _non_calculation_uid220_pastor_recommendation_pe(row)
        return missing_plugin_result(row, "sahmyook_document_interview_stage_not_auto_calculable")
    if uid == "212":
        return _calc_uid212_school_recommendation_pe(row, transcript, missing_plugin_result)
    return stored_rule_result(row, transcript, attendance)


def _non_calculation_uid220_pastor_recommendation_pe(row: Dict[str, Any]) -> Any:
    from susi27_university_formula_plugins import FormulaResult

    evidence = [
        "삼육대학교 2027 수시모집요강 공식 PDF",
        "재림교회목회자추천 체육학과: 1단계 서류(학생부)+실기, 2단계 1단계성적+면접",
        "서류는 학교생활기록부, 인성검사 종합 정성평가로 자동 교과 환산 대상이 아님",
        "예체능학과 수능최저학력기준 없음",
    ]
    return FormulaResult(
        status="non_calculation_track",
        university="삼육대학교",
        department=row.get("department", ""),
        admission_track=row.get("admission_track", ""),
        record_score=None,
        record_full_score=None,
        practical_full_score=None,
        full_practical_total=None,
        reflected_average_grade=None,
        selected_subjects=[],
        formula_key="SAHMYOOK_2027_PASTOR_RECOMMENDATION_PE_NON_CALCULATION",
        evidence=evidence,
        warnings=[],
    )


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if not value:
        return {}
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return {}


def _uid(row: Dict[str, Any]) -> str:
    return str(row.get("university_id") or row.get("대학ID") or "").strip()


def _calc_uid212_school_recommendation_pe(row: Dict[str, Any], transcript: List[Any], missing_plugin_result: Any) -> Any:
    from susi27_university_formula_plugins import FormulaResult

    grade_points = {1: 400.0, 2: 400.0, 3: 396.0, 4: 396.0, 5: 392.0, 6: 360.0, 7: 360.0, 8: 280.0, 9: 280.0}
    achievement_points = {"A": 400.0, "B": 396.0, "C": 392.0}
    selected_by_group: Dict[str, List[Dict[str, Any]]] = {}

    for item in transcript:
        if not _lte_3_1(item):
            continue
        group = _group(item)
        if group not in {"국어", "영어", "수학", "사회", "과학"}:
            continue
        point = None
        converted = None
        rank = getattr(item, "rank_grade", None)
        if rank is not None:
            converted = int(rank)
            point = grade_points.get(converted)
        else:
            achievement = str(getattr(item, "achievement", "") or "").upper()
            point = achievement_points.get(achievement)
            converted = achievement if point is not None else None
        if point is None:
            continue
        selected_by_group.setdefault(group, []).append(
            {
                "grade": getattr(item, "grade", None),
                "semester": getattr(item, "semester", None),
                "category": group,
                "subject": getattr(item, "subject", ""),
                "credit": float(getattr(item, "credit", 0) or 0),
                "converted_grade": converted,
                "point": point,
                "achievement": getattr(item, "achievement", None),
            }
        )

    group_scores = []
    for group, items in selected_by_group.items():
        credits = sum(x["credit"] for x in items)
        if credits > 0:
            average = sum(x["point"] * x["credit"] for x in items) / credits
            group_scores.append((average, group, items))
    if len(group_scores) < 2:
        return missing_plugin_result(row, "sahmyook_uid212_requires_two_reflectable_subject_groups")

    chosen = sorted(group_scores, key=lambda item: (-item[0], item[1]))[:2]
    selected = [item for _, _, items in chosen for item in items]
    credits = sum(x["credit"] for x in selected)
    if credits <= 0:
        return missing_plugin_result(row, "sahmyook_uid212_zero_credit_sum")
    record = sum(x["point"] * x["credit"] for x in selected) / credits
    avg_grade_values = [x["converted_grade"] for x in selected if isinstance(x["converted_grade"], int)]
    avg_grade = sum(avg_grade_values) / len(avg_grade_values) if avg_grade_values else None

    evidence = [
        "삼육대 2027 수시모집요강 주요사항: 학교장추천(체육) 학생부(교과)40% + 실기60%",
        "학교생활기록부 반영방법 p.51: 학교장추천 체육학과는 국어/영어/수학/탐구(사회,과학) 중 상위 2개 교과영역 전 과목 반영",
        "학교생활기록부 반영방법 p.52: 일반학과(부) 석차등급 변환표 1~2=A=100, 3~4=B=99, 5=C=98, 6~7=D=90, 8~9=E=70; 약학과 표는 별도",
        "학교생활기록부 반영방법 p.52: 진로선택 성취도 A=100, B=99, C=98",
    ]
    chosen_groups = [group for _, group, _ in chosen]
    return FormulaResult(
        status="ready",
        university="삼육대학교",
        department=row.get("department", ""),
        admission_track=row.get("admission_track", ""),
        record_score=round(record, 6),
        record_full_score=400.0,
        practical_full_score=600.0,
        full_practical_total=round(record + 600.0, 6),
        reflected_average_grade=round(avg_grade, 6) if avg_grade is not None else None,
        selected_subjects=selected,
        formula_key="SAHMYOOK_2027_SCHOOL_RECOMMENDATION_PE_TOP2_GROUPS",
        evidence=evidence + [f"선택 교과영역: {', '.join(chosen_groups)}"],
        warnings=[],
    )


def _lte_3_1(item: Any) -> bool:
    grade = int(getattr(item, "grade", 0) or 0)
    semester = int(getattr(item, "semester", 0) or 0)
    return grade < 3 or (grade == 3 and semester <= 1)


def _group(item: Any) -> str:
    category = str(getattr(item, "category", "") or "").strip()
    subject = str(getattr(item, "subject", "") or "").strip()
    text = category or subject
    if text.startswith("국어"):
        return "국어"
    if text.startswith("영어") or "영어" in text:
        return "영어"
    if text.startswith("수학"):
        return "수학"
    if text.startswith("사회") or text.startswith("역사") or text.startswith("도덕") or "한국사" in text or "윤리" in text:
        return "사회"
    if text.startswith("과학"):
        return "과학"
    return "기타"
