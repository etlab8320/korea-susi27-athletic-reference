from __future__ import annotations

from typing import Any, Dict, List


def calc_inha_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    non_calculation_result: Any,
) -> Any:
    """인하대 체육 관련 DB 행은 학생부종합 정성평가 전형이다."""
    return non_calculation_result(
        row,
        "인하대학교",
        "INHA_2027_DOCUMENT_EVALUATION_NON_CALC",
        [
            "인하대학교 2027 수시모집요강: 인하미래인재(면접형)는 서류종합평가 100 후 1단계70+면접30",
            "농어촌학생은 인하미래인재(서류형)과 동일한 서류종합평가 100 일괄합산",
            "스포츠과학과/체육교육과 해당 행에는 실기고사 및 교과 등급 환산 자동점수 산식 없음",
        ],
        "학생부종합 정성평가 전형은 자동 교과점수 산출 대상이 아님",
    )
