from __future__ import annotations

from typing import Any, Dict, List


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _practical_score(attendance: Dict[str, Any], default_full: float) -> float:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return max(0.0, min(default_full, _to_float(attendance.get("practical_score"))))
    event_scores = attendance.get("practical_event_scores")
    if isinstance(event_scores, dict):
        return max(0.0, min(default_full, sum(_to_float(value) for value in event_scores.values())))
    if isinstance(event_scores, list):
        return max(0.0, min(default_full, sum(_to_float(value) for value in event_scores)))
    return default_full


def calc_konyang_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    non_calculation_result: Any,
    missing_plugin_result: Any,
    simple_formula_result: Any,
    select_subjects_by_rule: Any,
    normalize_category: Any | None = None,
) -> Any:
    """건양대 2027 수시전형 모집요강 공식 확인본."""
    track = row.get("admission_track", "") or row.get("전형명", "")
    dept = row.get("department", "") or row.get("학과명", "")
    if "학생부종합" in track:
        return non_calculation_result(
            row,
            "건양대학교",
            "KONYANG_2027_DOCUMENT100_NON_CALC",
            ["건양대 스포츠의학전공 학생부종합은 서류100 정성평가로 등급 환산 산식 비대상"],
            "학생부종합/서류평가 row는 자동 교과 환산 대상이 아님",
        )

    if "재활퍼스널" in dept or "실기" in track:
        table = {1: 200.0, 2: 196.0, 3: 192.0, 4: 188.0, 5: 184.0, 6: 180.0, 7: 176.0, 8: 172.0, 9: 168.0}
        record_full = 200.0
        practical_full = 800.0
        key = "KONYANG_2027_REHAB_PT_PRACTICAL_RECORD20_PRACTICAL80"
    else:
        table = {1: 100.0, 2: 98.0, 3: 96.0, 4: 94.0, 5: 92.0, 6: 90.0, 7: 88.0, 8: 86.0, 9: 84.0}
        record_full = 100.0
        practical_full = 0.0
        key = "KONYANG_2027_SPORTS_MEDICINE_RECORD100"

    allowed_subjects = {"국어", "영어", "수학", "사회", "과학", "한국사"}
    selected, score, warnings = select_subjects_by_rule(
        transcript,
        allowed_subjects,
        (3, 1),
        table,
        top_n=6,
        career_mapping=None,
        use_credit_weight=True,
        selection_rule="top6_reflected_subjects_to_3_1_no_career_credit_weighted",
    )
    if not selected:
        return missing_plugin_result(row, "konyang_no_selectable_subjects")

    evidence = [
        "건양대학교 2027 수시전형 모집요강 lines 1798-1839, 3103-3155: 전 학년 공통 100%, 3학년 1학기까지, 국어·수학·영어·사회(한국사 포함)/과학 중 최고 6과목, 의학과 외 진로선택 미반영",
        "lines 1584-1597: 재활퍼스널트레이닝학과 일반[실기] 학생부교과 200 + 전공실기 800, 실기 최저점 320.4",
        "스포츠의학전공 교과/농어촌은 학생부교과 100%, 학생부종합은 서류100 정성평가",
        "별도 출결 배점 없음",
    ]
    practical_score = _practical_score(attendance, practical_full) if practical_full else 0.0
    result = simple_formula_result(
        row,
        "건양대학교",
        selected,
        score,
        record_full,
        practical_score,
        key,
        evidence,
        warnings,
    )
    if practical_full and practical_score < 320.4:
        result.status = "konyang_practical_below_minimum_ineligible"
        result.warnings = warnings + ["실기 최저점 320.4점 미만은 선발 대상에서 제외"]
    return result
