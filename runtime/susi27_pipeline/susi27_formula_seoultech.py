from __future__ import annotations

from typing import Any, Dict, List


UNIVERSITY = "서울과학기술대학교"
NON_CALC_KEY = "SEOULTECH_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"


def calc_seoultech_2027(row: Dict[str, Any], transcript: List[Any], attendance: Dict[str, Any], result_cls: Any) -> Any:
    department = str(row.get("department", "") or "")
    track = str(row.get("admission_track", "") or "")
    return result_cls(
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
        _evidence(track),
        ["학생부종합 서류/면접 정성평가 전형으로 교과 정량 자동산출 대상이 아님"],
    )


def _evidence(track: str) -> List[str]:
    return [
        "서울과학기술대학교 2027 수시모집요강 공식 PDF 기준",
        "학교생활우수자전형 스포츠과학과: 1단계 서류 100%(3배수), 2단계 1단계 70% + 면접 30%, 수능최저 없음",
        "기회균형전형_농어촌학생 스포츠과학과: 1단계 서류 100%(3배수), 2단계 1단계 70% + 면접 30%, 수능최저 없음",
        "학생부종합전형 전체는 학교생활기록부 등 전형자료를 바탕으로 정성적·종합적으로 평가",
        f"현재 전형: {track}",
    ]
