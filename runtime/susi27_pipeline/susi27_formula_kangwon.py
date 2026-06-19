from __future__ import annotations

from typing import Any, Dict, List


def _to_int(value: Any) -> int:
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return 0


def _school_violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get(
        "school_violence_measures",
        attendance.get("school_violence_measure", attendance.get("학교폭력조치", "")),
    )
    if isinstance(raw, list):
        return [measure for measure in (_to_int(value) for value in raw) if measure > 0]
    if isinstance(raw, str) and "," in raw:
        return [measure for measure in (_to_int(value) for value in raw.split(",")) if measure > 0]
    measure = _to_int(raw)
    return [measure] if measure > 0 else []


def _school_violence_rate(attendance: Dict[str, Any]) -> float:
    measures = _school_violence_measures(attendance)
    if not measures:
        return 0.0
    highest = max(measures)
    if highest <= 3:
        return 0.0
    if highest == 4:
        return 0.05
    if highest == 5:
        return 0.10
    if highest <= 7:
        return 0.15
    return 0.30


def calc_kangwon_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    FormulaResult: Any,
    normalize_category: Any,
    semester_lte: Any,
    non_calculation_result: Any,
    missing_plugin_result: Any,
    simple_formula_result: Any,
) -> Any:
    """강원대 2027 수시모집요강 공식 확인본.

    2027 수시모집요강에서 체육계열 계산 가능 행은 학생부교과
    실기우수자전형의 스포츠과학과/체육교육과다. 예전 체육학과
    실기 일반 잔존 행은 모집단위 자체가 없어 계산하지 않는다.
    """
    dept = row.get("department", "") or row.get("학과명", "")
    track = row.get("admission_track", "") or row.get("전형명", "")

    if "스포츠과학" in dept:
        allowed = {"국어", "영어", "체육"}
    elif "체육교육" in dept:
        allowed = {"국어", "영어", "사회", "체육"}
    else:
        return non_calculation_result(
            row,
            "강원대학교",
            "KANGWON_2027_NOT_IN_OFFICIAL_GUIDE",
            [
                "강원대학교 2027 수시모집요강 실기/실적(실기일반전형) 모집단위표에는 체육학과 실기 일반 행이 없음",
                "강원대학교 2027 수시모집요강 체육계열 계산 가능 행은 학생부교과(실기우수자전형)의 스포츠과학과/체육교육과로 확인",
            ],
            "공식 2027 수시모집요강 모집표에 해당 모집단위/전형 조합이 없어 자동 산출 금지",
        )

    if "실기우수자" not in track:
        return missing_plugin_result(
            row,
            "kangwon_only_practical_excellence_verified_for_2027",
        )

    table = {
        1: 1000.0,
        2: 970.0,
        3: 940.0,
        4: 910.0,
        5: 880.0,
        6: 850.0,
        7: 820.0,
        8: 790.0,
        9: 280.0,
    }
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for item in transcript:
        if not semester_lte(item, (3, 1)):
            continue
        group = normalize_category(item.category)
        if group not in allowed:
            continue
        base = {
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(item.credit),
        }
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
            regular.append({
                **base,
                "converted_grade": converted,
                "conversion_point": table[converted],
                "source": "rank_grade",
                "selection_rule": "all_reflected_regular_subjects_credit_weighted_90pct",
            })
        elif item.achievement and str(item.achievement).strip().upper() in {"A", "B", "C"}:
            converted = {"A": 1, "B": 2, "C": 4}[str(item.achievement).strip().upper()]
            career.append({
                **base,
                "converted_grade": converted,
                "conversion_point": table[converted],
                "source": "career_achievement",
                "selection_rule": "all_reflected_career_subjects_credit_weighted_10pct",
            })
        else:
            warnings.append(
                f"강원대 반영 제외(석차등급/ABC 성취도 없음): "
                f"{item.grade}-{item.semester} {item.subject}"
            )

    if not regular:
        return missing_plugin_result(row, "kangwon_no_regular_subjects")

    r_denom = sum(float(x["credit"]) for x in regular)
    regular_score = sum(float(x["conversion_point"]) * float(x["credit"]) for x in regular) / r_denom
    if career:
        c_denom = sum(float(x["credit"]) for x in career)
        career_score = sum(float(x["conversion_point"]) * float(x["credit"]) for x in career) / c_denom
        record_score = round(regular_score * 0.9 + career_score * 0.1, 6)
    else:
        record_score = round(regular_score, 6)
        warnings.append("진로선택 성취평가 과목이 없어 공통/일반선택 100% 예외 산식 적용")

    selected = regular + career
    total_before_deduction = record_score + 600.0
    violence_rate = _school_violence_rate(attendance)
    violence_deduction = round(total_before_deduction * violence_rate, 6)
    if violence_deduction:
        selected.append({
            "category": "학교폭력",
            "subject": "학생부종합 외 전형 취득총점 감점",
            "converted_grade": 0,
            "credit": 0,
            "school_violence_measures": _school_violence_measures(attendance),
            "deduction_rate": violence_rate,
            "deduction": violence_deduction,
        })
    evidence = [
        "강원대학교 2027 수시모집요강 lines 7152-7178: 학생부교과(실기우수자전형) 학생부교과 1000점 + 실기 600점 = 1600점",
        "lines 11452-11524: 1학년 1학기~3학년 1학기, 공통/일반 90% + 진로 10%, 진로 A=1/B=2/C=4",
        "lines 11539-11577: 등급점수 1=1000, 2=970, 3=940, 4=910, 5=880, 6=850, 7=820, 8=790, 9=280",
        "lines 7180-7205 및 7301-7344: 지그재그 런, 제자리멀리뛰기, 윗몸 일으키기 각 200점",
        "lines 11991-12075: 학교폭력 학생부종합 외 전형은 1~3호 감점 없음, 4호 5%, 5호 10%, 6~7호 15%, 8~9호 30% 감점",
    ]
    result = simple_formula_result(
        row, "강원대학교", selected, record_score, 1000.0, 600.0,
        "KANGWON_2027_CHUNCHEON_PRACTICAL_RECORD1000_PRACTICAL600", evidence, warnings,
    )
    if violence_deduction:
        result.full_practical_total = round(max(0.0, result.full_practical_total - violence_deduction), 6)
    return result
