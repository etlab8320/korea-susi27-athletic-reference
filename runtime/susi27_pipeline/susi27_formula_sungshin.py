from __future__ import annotations

from typing import Any, Dict, List


def calc_sungshin_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    non_calculation_result: Any,
    missing_plugin_result: Any,
) -> Any:
    """성신여대 DB 잔존 폐지 모집단위 안전 게이트."""
    if row.get("source_status") == "not_in_2027_official_guide":
        return non_calculation_result(
            row,
            "성신여자대학교",
            "SUNGSHIN_2027_NOT_IN_OFFICIAL_GUIDE",
            [
                "성신여자대학교 2027 수시모집요강 p.4: 창의융합학부 예체능전공 폐지",
                "성신여자대학교 2027 수시모집요강 자유전공은 간호·사범·예체능계열 학과 선택 불가",
            ],
            "공식 2027 수시모집요강 모집단위에 해당 행이 없어 자동 산출 금지",
        )
    return missing_plugin_result(row, "sungshin_requires_current_official_row_mapping")
