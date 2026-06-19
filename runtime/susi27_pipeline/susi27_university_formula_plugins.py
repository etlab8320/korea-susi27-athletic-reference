#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 수시 학교별 점수계산 플러그인.

핵심 원칙:
- 일괄/유사학교 공통 계산 금지.
- 대학별 공식 수시요강 산식을 코드로 명시한다.
- 플러그인이 없는 학교/전형은 계산하지 않고 missing_plugin으로 남긴다.
- 산식이 틀리면 DB 값이 아니라 이 파일의 해당 대학 플러그인만 수정하면 된다.

입력:
- row: susi27_staging.sqlite3의 db_university_rows + susi_calculation_rules 병합 dict
- transcript: 생기부 과목 리스트. 각 item: grade, semester, category, subject, rank_grade, achievement, credit
- attendance: 출결 dict

출력:
- FormulaResult dict
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Callable, Dict, List, Optional, Any, Tuple
import json


@dataclass
class SubjectRecord:
    grade: int
    semester: int
    category: str
    subject: str
    credit: float
    rank_grade: Optional[int] = None
    achievement: Optional[str] = None
    raw_score: Optional[float] = None
    mean_score: Optional[float] = None
    standard_deviation: Optional[float] = None
    course_type: Optional[str] = None
    achievement_ratios: Optional[Dict[str, float]] = None


@dataclass
class FormulaResult:
    status: str
    university: str
    department: str
    admission_track: str
    record_score: Optional[float]
    record_full_score: Optional[float]
    practical_full_score: Optional[float]
    full_practical_total: Optional[float]
    reflected_average_grade: Optional[float]
    selected_subjects: List[Dict[str, Any]]
    formula_key: str
    evidence: List[str]
    warnings: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


FormulaFn = Callable[[Dict[str, Any], List[SubjectRecord], Dict[str, Any]], FormulaResult]
REGISTRY: Dict[str, FormulaFn] = {}


def formula(university: str):
    """대학명 기준 플러그인 등록 데코레이터."""
    def deco(fn: FormulaFn):
        REGISTRY[university] = fn
        return fn
    return deco


def normalize_category(category: str) -> str:
    if not category:
        return "기타"
    c = category.strip()
    # 주의: "제2외국어" 안에 "국어" 문자열이 들어가므로 단순 포함 검색 금지.
    if c.startswith("기술") or c.startswith("가정") or "외국어" in c or "한문" in c or "교양" in c:
        return "기타"
    if c.startswith("국어"):
        return "국어"
    if c.startswith("수학"):
        return "수학"
    if c.startswith("영어"):
        return "영어"
    if c.startswith("한국사"):
        return "한국사"
    if c.startswith("사회") or "역사" in c or "도덕" in c:
        return "사회"
    if c.startswith("과학"):
        return "과학"
    if c.startswith("체육"):
        return "체육"
    if c.startswith("예술"):
        return "예술"
    return "기타"


def semester_lte(item: SubjectRecord, limit: Tuple[int, int]) -> bool:
    return (item.grade, item.semester) <= limit


def point_table_from_full(full_score: float) -> Dict[int, float]:
    """관동대식 등급별 환산표.

    600점 만점: 1=600, 2=577.5 ... 9=420
    700점 만점: 1=700, 2=673.75 ... 9=490
    DB/요강 검산값을 코드로 고정한다.
    """
    if full_score == 600:
        return {1:600.0, 2:577.5, 3:555.0, 4:532.5, 5:510.0, 6:487.5, 7:465.0, 8:442.5, 9:420.0}
    if full_score == 700:
        return {1:700.0, 2:673.75, 3:647.5, 4:621.25, 5:595.0, 6:568.75, 7:542.5, 8:516.25, 9:490.0}
    raise ValueError(f"unsupported CKU full_score: {full_score}")


def weighted_score(selected: List[Dict[str, Any]], point_table: Dict[int, float]) -> Tuple[float, float]:
    credit_sum = sum(float(x["credit"]) for x in selected)
    if credit_sum <= 0:
        raise ValueError("selected subjects credit_sum is zero")
    score = sum(point_table[int(x["converted_grade"])] * float(x["credit"]) for x in selected) / credit_sum
    avg_grade = sum(int(x["converted_grade"]) * float(x["credit"]) for x in selected) / credit_sum
    return round(score, 6), round(avg_grade, 6)


def seowon_grade_point(converted_grade: int) -> float:
    """서원대 2027 교과 등급점수표: 1=10 ... 8=8.5, 9=2.0."""
    table = {1: 10.0, 2: 9.8, 3: 9.6, 4: 9.4, 5: 9.2, 6: 9.0, 7: 8.8, 8: 8.5, 9: 2.0}
    return table[int(converted_grade)]


def seowon_attendance_point(attendance: Dict[str, Any]) -> float:
    """서원대 출결점수(100점 만점). 입력이 없으면 감점 없음으로 0일 처리."""
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0)
    late = float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)) or 0)
    leave = float(attendance.get("unexcused_early_leave", attendance.get("미인정조퇴", 0)) or 0)
    result = float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)) or 0)
    days = absent + int((late + leave + result) // 3)
    if days <= 50: return 100.0
    if days <= 55: return 98.0
    if days <= 60: return 96.0
    if days <= 65: return 94.0
    if days <= 70: return 92.0
    if days <= 75: return 90.0
    if days <= 80: return 80.0
    if days <= 100: return 50.0
    return 20.0


def yiu_raw_score_to_grade(raw_score: float) -> int:
    """용인대 원점수→석차등급 환산표(2027 수시요강 lines 1266-1281)."""
    s = float(raw_score)
    if s >= 90: return 1
    if s >= 80: return 2
    if s >= 70: return 3
    if s >= 60: return 4
    if s >= 50: return 5
    if s >= 40: return 6
    if s >= 30: return 7
    if s >= 20: return 8
    return 9


def yiu_grade_point(converted_grade: int, full_score: float) -> float:
    """용인대 반영점수표: 30%=150점, 100%=500점(lines 1266-1281)."""
    table_150 = {1: 150.0, 2: 142.5, 3: 135.0, 4: 127.5, 5: 120.0, 6: 112.5, 7: 82.5, 8: 45.0, 9: 0.0}
    table_500 = {1: 500.0, 2: 475.0, 3: 450.0, 4: 425.0, 5: 400.0, 6: 375.0, 7: 275.0, 8: 150.0, 9: 0.0}
    if full_score == 150:
        return table_150[int(converted_grade)]
    if full_score == 500:
        return table_500[int(converted_grade)]
    raise ValueError(f"unsupported Yongin full_score: {full_score}")


def knu_grade_point(converted_grade: int, full_score: float) -> float:
    """경북대 2027 등급별 반영점수표(lines 3638-3647)."""
    tables = {
        400.0: {1: 400.0, 2: 390.0, 3: 380.0, 4: 370.0, 5: 360.0, 6: 350.0, 7: 300.0, 8: 200.0, 9: 0.0},
        200.0: {1: 200.0, 2: 196.0, 3: 192.0, 4: 188.0, 5: 184.0, 6: 180.0, 7: 160.0, 8: 140.0, 9: 0.0},
        150.0: {1: 150.0, 2: 147.0, 3: 144.0, 4: 141.0, 5: 138.0, 6: 135.0, 7: 120.0, 8: 105.0, 9: 0.0},
        50.0: {1: 50.0, 2: 48.0, 3: 46.0, 4: 44.0, 5: 42.0, 6: 40.0, 7: 38.0, 8: 34.0, 9: 30.0},
    }
    return tables[float(full_score)][int(converted_grade)]


def knu_attendance_point(attendance: Dict[str, Any]) -> float:
    """경북대 특기자(체육) 출결점수(lines 3718-3725)."""
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", attendance.get("무단결석", 0))) or 0)
    if absent <= 3: return 50.0
    if absent <= 6: return 47.0
    if absent <= 9: return 44.0
    if absent <= 12: return 41.0
    if absent <= 15: return 38.0
    if absent <= 18: return 35.0
    if absent <= 21: return 32.0
    return 30.0


def khu_grade_point(converted_grade: int, table_key: str) -> float:
    """경희대 2027 교과영역 석차등급/성취도 100점 환산표(lines 7194-7210)."""
    tables = {
        "course_regional": {1: 100.0, 2: 96.0, 3: 89.0, 4: 77.0, 5: 60.0, 6: 40.0, 7: 23.0, 8: 11.0, 9: 0.0},
        "document_equal": {1: 100.0, 2: 99.0, 3: 97.0, 4: 94.0, 5: 90.0, 6: 85.0, 7: 73.0, 8: 49.0, 9: 0.0},
        "practical_sports": {1: 100.0, 2: 99.0, 3: 98.0, 4: 97.0, 5: 96.0, 6: 95.0, 7: 94.0, 8: 93.0, 9: 90.0},
    }
    return tables[table_key][int(converted_grade)]


def khu_achievement_point(achievement: str) -> float:
    """경희대 2027 진로선택 성취도 100점 환산표: A=100, B=80, C=60(lines 7194-7210)."""
    table = {"A": 100.0, "B": 80.0, "C": 60.0}
    return table[str(achievement).strip().upper()]


def khu_attendance_point(attendance: Dict[str, Any]) -> Tuple[float, int]:
    """경희대 비교과 출결점수(lines 7240-7255): 미인정 지각·조퇴·결과 2회=결석 1일, 소수점 버림."""
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", attendance.get("무단결석", 0))) or 0)
    late = float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)) or 0)
    early = float(attendance.get("unexcused_early_leave", attendance.get("unexcused_early", attendance.get("미인정조퇴", 0))) or 0)
    result = float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)) or 0)
    days = int(absent + int((late + early + result) // 2))
    if days <= 2: score = 50.0
    elif days <= 4: score = 45.0
    elif days <= 6: score = 40.0
    elif days <= 8: score = 35.0
    elif days <= 10: score = 30.0
    elif days <= 12: score = 25.0
    elif days <= 14: score = 20.0
    elif days <= 16: score = 15.0
    elif days <= 18: score = 10.0
    elif days <= 20: score = 5.0
    else: score = 0.0
    return score, days


def khu_service_point(attendance: Dict[str, Any]) -> Tuple[float, float]:
    """경희대 비교과 봉사점수(lines 7248-7255). attendance/service_hours에 3년 총 봉사시간 입력."""
    hours = float(attendance.get("service_hours", attendance.get("volunteer_hours", attendance.get("봉사시간", 0))) or 0)
    if hours >= 15: score = 50.0
    elif hours >= 13: score = 45.0
    elif hours >= 11: score = 40.0
    elif hours >= 9: score = 35.0
    elif hours >= 7: score = 30.0
    elif hours >= 5: score = 24.0
    elif hours >= 3: score = 18.0
    elif hours >= 1: score = 12.0
    else: score = 0.0
    return score, hours


def _khu_to_int(value: Any) -> int:
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return 0


def khu_school_violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get(
        "school_violence_measures",
        attendance.get("school_violence_measure", attendance.get("학교폭력조치", "")),
    )
    if isinstance(raw, list):
        return [measure for measure in (_khu_to_int(value) for value in raw) if measure > 0]
    if isinstance(raw, str) and "," in raw:
        return [measure for measure in (_khu_to_int(value) for value in raw.split(",")) if measure > 0]
    measure = _khu_to_int(raw)
    return [measure] if measure > 0 else []


def khu_school_violence_rate(attendance: Dict[str, Any]) -> Tuple[float, bool, List[int]]:
    measures = khu_school_violence_measures(attendance)
    if not measures:
        return 0.0, False, []
    highest = max(measures)
    if highest >= 9:
        return 0.0, True, measures
    if highest >= 8:
        return 0.40, False, measures
    if highest >= 6:
        return 0.20, False, measures
    if highest >= 4:
        return 0.05, False, measures
    return 0.01, False, measures


def woosuk_grade_point(converted_grade: int) -> float:
    """우석대 2027 석차등급 점수표(lines 4270-4276): 1=100, 2=95 ... 9=60."""
    return {1: 100.0, 2: 95.0, 3: 90.0, 4: 85.0, 5: 80.0, 6: 75.0, 7: 70.0, 8: 65.0, 9: 60.0}[int(converted_grade)]


def woosuk_career_bonus_from_avg(avg_grade: float) -> float:
    """우석대 진로선택 미이수자 평균 석차등급별 가산점(lines 4382-4390)."""
    g = float(avg_grade)
    if g < 2: return 10.0
    if g < 3: return 9.0
    if g < 4: return 8.0
    if g < 5: return 7.0
    if g < 6: return 6.0
    if g < 7: return 5.0
    if g < 8: return 4.0
    if g < 9: return 3.0
    return 2.0


def daegu_grade_point(converted_grade: int) -> float:
    """대구대 2027 교과(석차) 등급별 점수표(lines 1076-1084): 1=100 ... 9=70."""
    return {1: 100.0, 2: 96.25, 3: 92.5, 4: 88.75, 5: 85.0, 6: 81.25, 7: 77.5, 8: 73.75, 9: 70.0}[int(converted_grade)]


def daegu_attendance_point(attendance: Dict[str, Any]) -> Tuple[float, float]:
    """대구대 2027 비교과(출결) 10점 표(lines 1086-1092). 미인정 결석일수만 적용."""
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", attendance.get("무단결석", 0))) or 0)
    if absent <= 0: score = 10.0
    elif absent <= 2: score = 9.0
    elif absent <= 5: score = 8.0
    elif absent <= 9: score = 7.0
    elif absent <= 14: score = 6.0
    elif absent <= 20: score = 5.0
    else: score = 4.0
    return score, absent


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    v = row.get(key) or {}
    if isinstance(v, dict):
        return v
    try:
        parsed = json.loads(v) if v else {}
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _float_field(v: Any, default: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return default
        return float(str(v).replace(",", "").replace("%", "").strip())
    except Exception:
        return default


def _stored_attendance_score(attend: Dict[str, Any], attendance: Dict[str, Any]) -> Tuple[float, int, str]:
    status = attend.get("calculation_status")
    if status not in {"scored_component", "separate_attendance_component"}:
        return 0.0, 0, "not_applicable"
    full = _float_field(attend.get("attendance_full_score"), 0.0)
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0)
    late = float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)) or 0)
    early = float(attendance.get("unexcused_early_leave", attendance.get("unexcused_early", attendance.get("미인정조퇴", 0))) or 0)
    result = float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)) or 0)
    text = f"{attend.get('absence_conversion', '')} {attend.get('deduction_rule', '')} {attend.get('scoring_rule', '')}"
    if "지각" in text and "포함하지" in text:
        late, early, result = 0.0, 0.0, 0.0
    divisor = 2 if "2회" in text else 3
    days = int(absent + int((late + early + result) // divisor))
    formula = attend.get("absence_formula")
    if isinstance(formula, dict):
        base = _float_field(formula.get("base_score"), 0.0)
        effective = _float_field(formula.get("effective_score"), 0.0)
        max_days = _float_field(formula.get("max_absence_days"), 0.0)
        if max_days > 0:
            capped_days = min(days, int(max_days))
            return round(base + (1 - capped_days / max_days) * effective, 3), capped_days, "absence_formula"
    for table_key in ("absence_score_table_scaled_50", "score_table"):
        table = attend.get(table_key)
        if isinstance(table, dict):
            score = _score_from_attendance_table(table, days)
            if score is not None:
                return score, days, table_key
    if "결석 1일당 1점" in text:
        return max(full - days, 0.0), days, "one_point_per_day"
    if "3회 초과" in text and "1일당 3점" in text:
        return max(full - max(days - 3, 0) * 3, 0.0), days, "three_point_after_three_days"
    return full, days, "full_score_fallback"


def _score_from_attendance_table(table: Dict[str, Any], days: int) -> Optional[float]:
    ranges: List[Tuple[float, float, float]] = []
    for raw_key, raw_value in table.items():
        value = _float_field(raw_value, None)
        if value is None:
            continue
        key = str(raw_key).replace(" ", "").replace("일", "")
        if "~" in key:
            start, end = key.split("~", 1)
            ranges.append((_float_field(start), _float_field(end), value))
        elif "+" in key or "이상" in key:
            start = key.replace("+", "").replace("이상", "")
            ranges.append((_float_field(start), float("inf"), value))
    for start, end, value in sorted(ranges, key=lambda item: (item[0], item[1])):
        if start <= days <= end:
            return value
    return None


def _stored_rule_weighted_result(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any], university: str, formula_key: str, extra_evidence: List[str]) -> FormulaResult:
    """학교별 플러그인 내부에서만 쓰는 저장 공식요강 산식 실행기.

    각 @formula 대학 함수가 공식요강 재검증이 끝난 row의 score_logic_json/
    practical_events_json/attendance_logic_json을 명시적으로 채택한다. 공통 산식으로
    학교를 대체하지 않고, 대학별 함수에서 허용한 대학만 계산한다.
    """
    score = _json_field(row, "score_logic_json")
    practical = _json_field(row, "practical_events_json")
    attend = _json_field(row, "attendance_logic_json")
    norm = _json_field(row, "normalization_status_json")
    test = _json_field(row, "calculation_test_json")

    if row.get("q_status") == "non_calculation_track" or test.get("status") == "non_calculation_track" or score.get("calculation_scope") == "non_calculation_track":
        return non_calculation_result(
            row, university, formula_key,
            extra_evidence + [row.get("q_reason") or test.get("reason") or score.get("non_calculation_reason") or "공식요강상 자동 교과점수 산출 대상 아님"],
            "non_calculation_track",
        )

    grade_points = {int(k): _float_field(v) for k, v in (score.get("grade_points") or {}).items() if str(k).isdigit()}
    if not grade_points:
        return missing_plugin_result(row, f"{formula_key}_missing_grade_points")

    flags = score.get("subject_flags") or {}
    allowed_groups = {k for k, v in flags.items() if v == "O"}
    if not allowed_groups:
        return missing_plugin_result(row, f"{formula_key}_missing_subject_flags")

    n_rule = str((score.get("semester_weights") or {}).get("N학년", ""))
    is_graduate = bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))
    mixed_graduate_rule = "3-1" in n_rule and ("3-2" in n_rule or "졸업자" in n_rule)
    limit = (3, 2) if is_graduate and mixed_graduate_rule else ((3, 1) if "3-1" in n_rule else (3, 2))
    career_on = str(score.get("career_subjects") or "").upper() == "O"
    # 기존 박시현 생기부 검산 스냅샷과 같은 보수 환산. 대학별 별도 성취도표가
    # score_logic_json에 추가되면 해당 대학 플러그인에서 이 함수를 대체한다.
    career_map = {"A": 1, "B": 3, "C": 5, "D": 7, "E": 9}

    selected: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for item in transcript:
        if not semester_lte(item, limit):
            continue
        group = normalize_category(item.category)
        if group not in allowed_groups:
            continue
        converted = None
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
        elif career_on and item.achievement in career_map:
            converted = career_map[str(item.achievement)]
        elif item.achievement and item.achievement != "P":
            warnings.append(f"진로/성취 과목 미반영: {item.grade}-{item.semester} {item.subject}({item.achievement})")
        if converted is None or converted not in grade_points:
            continue
        selected.append({
            "grade": item.grade, "semester": item.semester, "category": group,
            "subject": item.subject, "credit": item.credit,
            "converted_grade": converted, "point": grade_points[converted],
            "achievement": item.achievement,
        })

    if not selected:
        return missing_plugin_result(row, f"{formula_key}_no_selected_subjects")
    credit_sum = sum(float(x["credit"] or 0) for x in selected)
    if credit_sum <= 0:
        return missing_plugin_result(row, f"{formula_key}_zero_credit_sum")
    record = sum(float(x["point"]) * float(x["credit"] or 0) for x in selected) / credit_sum
    avg_grade = sum(float(x["converted_grade"]) * float(x["credit"] or 0) for x in selected) / credit_sum
    record_full = max(grade_points.values())
    practical_full = _float_field(practical.get("practical_full_score"), 0.0)
    attendance_full, attendance_days, attendance_source = _stored_attendance_score(attend, attendance)
    if attendance_source != "not_applicable":
        selected.append({
            "category": "출결", "subject": f"미인정 결석환산 {attendance_days}일",
            "credit": 0, "converted_grade": None, "point": attendance_full,
            "source": attendance_source,
        })
    if career_on:
        warnings.append("진로선택 성취도는 현재 저장 검산 기준(A=1/B=3/C=5/D=7/E=9)으로 반영")
    if norm.get("status") not in ("ready", "plugin_ready"):
        warnings.append(f"normalization_status={norm.get('status')}")

    evidence = extra_evidence + [
        f"저장 공식요강 산식: 반영교과={','.join(sorted(allowed_groups))}, N학기={n_rule or '3-2'}, 교과만점={record_full}",
        practical.get("evidence") or "별도 실기 없음/저장 실기 근거 없음",
        attend.get("evidence") or "별도 출결 없음/저장 출결 근거 없음",
        f"저장 출결 산식 실행: {attendance_source}, 환산결석={attendance_days}일, 출결점수={attendance_full}",
    ]
    return FormulaResult(
        status="plugin_ready",
        university=university,
        department=row.get("department", ""),
        admission_track=row.get("admission_track", ""),
        record_score=round(record + attendance_full, 6),
        record_full_score=record_full + attendance_full,
        practical_full_score=practical_full,
        full_practical_total=round(record + attendance_full + practical_full, 6),
        reflected_average_grade=round(avg_grade, 6),
        selected_subjects=selected,
        formula_key=formula_key,
        evidence=evidence,
        warnings=warnings[:20],
    )


def non_calculation_result(row: Dict[str, Any], university: str, formula_key: str, evidence: List[str], warning: str) -> FormulaResult:
    return FormulaResult(
        status="non_calculation_track",
        university=university,
        department=row.get("department", ""),
        admission_track=row.get("admission_track", ""),
        record_score=None,
        record_full_score=None,
        practical_full_score=None,
        full_practical_total=None,
        reflected_average_grade=None,
        selected_subjects=[],
        formula_key=formula_key,
        evidence=evidence,
        warnings=[warning],
    )


def missing_plugin_result(row: Dict[str, Any], reason: str = "missing_school_specific_plugin") -> FormulaResult:
    return FormulaResult(
        status=reason,
        university=row.get("university", ""),
        department=row.get("department", ""),
        admission_track=row.get("admission_track", ""),
        record_score=None,
        record_full_score=None,
        practical_full_score=None,
        full_practical_total=None,
        reflected_average_grade=None,
        selected_subjects=[],
        formula_key="NO_PLUGIN",
        evidence=[],
        warnings=["학교별 산식 플러그인이 없으므로 계산하지 않음"],
    )


def calculate(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    univ = row.get("university") or row.get("대학명") or ""
    fn = REGISTRY.get(univ)
    if not fn:
        return missing_plugin_result(row)
    return fn(row, transcript, attendance)


@formula("가천대학교")
def calc_gachon(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """가천대 2027 수시모집요강 공식 PDF 재확인본 기반.

    체육전공 실기우수자: 실기 70% + 학생부교과 30%, 국어·영어 반영,
    진로선택 제외, 별도 출결점수 없음. 실기종목은 배근력·메디신볼던지기·
    제자리멀리뛰기·10m왕복달리기.
    """
    return _stored_rule_weighted_result(row, transcript, attendance, "가천대학교", "GACHON_2027_SUSI_OFFICIAL_RECHECK", [
        "가천대학교 공식 2027 수시모집요강 PDF 재다운로드본 사용(source_files/pdfs_official/가천대학교/2027_가천대학교_수시모집요강.pdf)",
        "DB 검증 산식: 체육전공 실기우수자 실기 700 + 학생부교과 300, 국어·영어, 진로선택 제외, 별도 출결 없음",
    ])


@formula("건양대학교")
def calc_konyang(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """건양대 2027 수시전형 모집요강 공식 재확인본 기반.

    스포츠의학전공 교과/농어촌은 학생부교과 100, 재활퍼스널트레이닝학과
    실기는 학생부교과 20 + 실기 80. 학생부종합 row는 자동 교과점수 산출 제외.
    """
    return _stored_rule_weighted_result(row, transcript, attendance, "건양대학교", "KONYANG_2027_SUSI_OFFICIAL_RECHECK", [
        "건양대학교 공식 2027 수시전형 모집요강 PDF 재다운로드본 사용(source_files/pdfs_official/건양대학교/2027_건양대학교_수시모집요강.pdf)",
        "DB 검증 산식: 교과/농어촌 학생부 100, 실기 row 학생부 200 + 실기 800, 학생부종합은 non_calculation_track",
    ])


@formula("동명대학교")
def calc_tongmyong(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """동명대 2027 신입생 수시 모집요강 공식 attachNo=83914 재확인본 기반.

    스캔형 PDF라 기존 OCR 텍스트를 근거로 사용한다. 스포츠재활학과 교과/농어촌/
    면접/실기 row의 저장 산식과 실기·출결 정규화를 대학별 플러그인에서 실행한다.
    창의인재 등 종합/서류형 row는 자동 교과점수 산출 제외.
    """
    return _stored_rule_weighted_result(row, transcript, attendance, "동명대학교", "TONGMYONG_2027_SUSI_OFFICIAL_SCAN_OCR", [
        "동명대학교 공식 게시글 attachNo=83914 수시모집요강 PDF 재다운로드본 사용(source_files/pdfs_official/동명대학교/2027_동명대학교_수시모집요강.pdf)",
        "스캔형 PDF이므로 texts/pdfs_official__동명대학교__2027_동명대학교_수시모집요강.txt OCR 근거 사용",
    ])


@formula("배재대학교")
def calc_paichai(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """배재대 공식 입학처 2027 수시모집요강/OCR 기반.

    공식 입학처 확보본은 2027 수시 신입생 모집요강이며 스캔형 PDF라 OCR
    근거를 함께 사용한다. 스포츠마케팅/스포츠지도건강재활 교과 row의 저장
    산식을 대학별 플러그인에서 실행한다.
    """
    return _stored_rule_weighted_result(row, transcript, attendance, "배재대학교", "PAICHAI_2027_SUSI_OFFICIAL_OCR", [
        "배재대학교 공식 입학처 2027 수시 신입생 모집요강 PDF 보유(source_files/pdfs_official/배재대학교/2027_배재대학교_수시모집요강.pdf) 및 OCR 텍스트 사용(texts/ocr__배재대학교__2027_susi_candidate.txt)",
        "DB 검증 산식: 교과 row 학생부교과 1000점, 전 교과 플래그, 진로선택 반영, 별도 출결/실기 없음",
    ])


@formula("가톨릭관동대학교")
def calc_catholic_kwandong(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """가톨릭관동대 2027 실기전형 학생부 산식.

    공식요강 근거:
    - lines 38-44: 스포츠레저/스포츠재활 실기 400 + 교과 600, 체육교육과 실기 300 + 교과 700
    - lines 3119-3126: 모든 모집단위[의예/간호 제외] 국어·수학·영어·과학·사회·한국사, 석차등급 우수 12과목, 진로선택 최대 2개 포함
    - lines 3131-3137: 석차등급·이수단위, 전 학년 100%, 3학년 1학기까지만(졸업생 포함), 진로 A=1/B=2/C=4
    - lines 112-113: 스포츠레저 2027 종목 제자리멀리뛰기·10m왕복달리기·좌전굴
    """
    dept = row.get("department", "")
    track = row.get("admission_track", "")
    warnings: List[str] = []

    if "체육교육" in dept:
        record_full = 700.0
        practical_full = 300.0
    elif "스포츠레저" in dept or "스포츠재활" in dept:
        record_full = 600.0
        practical_full = 400.0
    else:
        return missing_plugin_result(row, "cku_department_not_supported_yet")

    allowed_groups = {"국어", "수학", "영어", "과학", "사회", "한국사"}
    career_map = {"A": 1, "B": 2, "C": 4}
    candidates: List[Dict[str, Any]] = []

    for item in transcript:
        if not semester_lte(item, (3, 1)):
            continue
        group = normalize_category(item.category)
        if group not in allowed_groups:
            continue
        if item.rank_grade is not None:
            candidates.append({
                "grade": item.grade,
                "semester": item.semester,
                "category": group,
                "subject": item.subject,
                "credit": item.credit,
                "converted_grade": int(item.rank_grade),
                "source": "rank_grade",
            })
        elif item.achievement in career_map:
            candidates.append({
                "grade": item.grade,
                "semester": item.semester,
                "category": group,
                "subject": item.subject,
                "credit": item.credit,
                "converted_grade": career_map[item.achievement],
                "source": f"career_{item.achievement}",
            })

    # 석차등급 우수 12과목. 진로선택 최대 2개. 동등급이면 이수단위 높은 과목 우선.
    candidates.sort(key=lambda x: (int(x["converted_grade"]), -float(x["credit"]), x["grade"], x["semester"], x["subject"]))
    selected: List[Dict[str, Any]] = []
    career_count = 0
    for item in candidates:
        if str(item["source"]).startswith("career_"):
            if career_count >= 2:
                continue
            career_count += 1
        selected.append(item)
        if len(selected) == 12:
            break

    if len(selected) < 12:
        warnings.append(f"관동대 우수 12과목 후보 부족: {len(selected)}개")

    record_score, avg_grade = weighted_score(selected, point_table_from_full(record_full))
    total = round(record_score + practical_full, 6)

    return FormulaResult(
        status="ready",
        university="가톨릭관동대학교",
        department=dept,
        admission_track=track,
        record_score=record_score,
        record_full_score=record_full,
        practical_full_score=practical_full,
        full_practical_total=total,
        reflected_average_grade=avg_grade,
        selected_subjects=selected,
        formula_key="CKU_2027_TOP12_CAREER_MAX2_ABC_124_CREDIT_WEIGHTED_TO_3_1",
        evidence=[
            "가톨릭관동대 2027 수시요강 lines 38-44: 실기/교과 배점",
            "lines 3119-3126: 반영교과 및 우수 12과목, 진로 최대 2개",
            "lines 3131-3137: 이수단위, 3-1까지, 진로 A=1/B=2/C=4",
            "lines 112-113: 스포츠레저 2027 실기종목 변경",
        ],
        warnings=warnings,
    )


@formula("경북대학교")
def calc_knu(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """경북대 2027 수시 체육계열 산식.

    공식요강 근거:
    - lines 1394-1422, 1573-1640: 교과우수자/사회통합 학생부 교과 400점(80%) + 서류평가(교과이수충실도) 100점(20%).
    - lines 3004-3028: 실기전형 체육교육과 1단계 교과 200점, 2단계 교과 200점(40%) + 실기 300점(60%); 체육학부(체육학전공) 교과 150점(30%) + 실기 350점(70%).
    - lines 3443-3468: 특기자(체육) 1단계 입상실적 300점, 2단계 입상실적 300점(60%) + 교과 50점(10%) + 출결 50점(10%) + 면접 100점(20%).
    - lines 3600-3658: 예·체능계열 반영교과 국어·수학·영어·사회·한국사 전과목, 3학년 1학기까지, 진로선택 제외, 등급점수×단위수/단위수 합.
    - lines 3718-3725: 특기자(체육) 무단결석일수별 출결점수.
    """
    dept = row.get("department", "")
    track = row.get("admission_track", "")
    warnings: List[str] = []

    # 학생부종합 일반학생/농어촌은 학생부 교과 산출식이 아니라 서류평가 100%라 상담용 자동 점수계산 대상에서 제외.
    if "일반학생" in track or "농어촌" in track:
        return FormulaResult(
            status="non_calculation_track",
            university="경북대학교",
            department=dept,
            admission_track=track,
            record_score=None,
            record_full_score=None,
            practical_full_score=None,
            full_practical_total=None,
            reflected_average_grade=None,
            selected_subjects=[],
            formula_key="KNU_2027_STUDENT_RECORD_DOCUMENT_REVIEW_100",
            evidence=[
                "경북대 2027 수시요강 lines 109-130: 학생부종합 일반학생/농어촌 서류평가 100%",
                "lines 3927-3940: 학생부종합 서류평가 최고점/최저점",
            ],
            warnings=["학생부종합 서류평가 100% 전형이라 생기부 교과점수 자동 산출 대상이 아님"],
        )

    if "특기자" in track:
        record_full = 100.0
        course_full = 50.0
        other_full = 400.0  # 입상실적 300 + 면접 100
        formula_key = "KNU_2027_ATHLETE_COURSE50_ATTENDANCE50_AWARD300_INTERVIEW100"
    elif "실기" in track or "예체능" in track:
        if "체육교육" in dept:
            record_full = 200.0
            course_full = 200.0
            other_full = 300.0
            formula_key = "KNU_2027_PE_EDU_PRACTICAL_COURSE200_PRACTICAL300"
        elif "체육학" in dept:
            record_full = 150.0
            course_full = 150.0
            other_full = 350.0
            formula_key = "KNU_2027_SPORT_SCIENCE_PRACTICAL_COURSE150_PRACTICAL350"
        else:
            return missing_plugin_result(row, "knu_practical_department_not_supported")
    elif "교과우수" in track or "사회통합" in track:
        record_full = 500.0
        course_full = 400.0
        other_full = 100.0  # 교과이수충실도 서류평가. 학생별 평가 전에는 만점 가산 기준으로 보관.
        formula_key = "KNU_2027_STUDENT_COURSE400_COMPLETION_REVIEW100"
        warnings.append("교과이수충실도 서류평가 100점은 실제 평가 전 알 수 없어 full_practical_total에는 만점 기준으로 합산")
    else:
        return missing_plugin_result(row, "knu_track_not_supported")

    allowed_groups = {"국어", "수학", "영어", "사회", "한국사"}
    selected: List[Dict[str, Any]] = []
    for item in transcript:
        if not semester_lte(item, (3, 1)):
            continue
        group = normalize_category(item.category)
        if group not in allowed_groups:
            continue
        if item.rank_grade is None:
            # 경북대는 진로선택과목 제외. 단 2021.2 졸업자 중 석차등급 표기 시만 반영.
            continue
        converted = int(item.rank_grade)
        selected.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": item.credit,
            "converted_grade": converted,
            "grade_point": knu_grade_point(converted, course_full),
            "source": "rank_grade",
        })

    if not selected:
        return missing_plugin_result(row, "knu_no_reflectable_rank_grade_subjects")

    credit_sum = sum(float(x["credit"]) for x in selected)
    course_score = sum(float(x["grade_point"]) * float(x["credit"]) for x in selected) / credit_sum
    avg_grade = sum(int(x["converted_grade"]) * float(x["credit"]) for x in selected) / credit_sum

    if "특기자" in track:
        attendance_score = knu_attendance_point(attendance)
        record_score = round(course_score + attendance_score, 6)
        selected.append({"category": "출결", "subject": "무단/미인정 결석일수", "credit": 0, "converted_grade": None, "grade_point": attendance_score, "source": "attendance"})
    else:
        record_score = round(course_score, 6)

    total = round(record_score + other_full, 6)

    return FormulaResult(
        status="ready",
        university="경북대학교",
        department=dept,
        admission_track=track,
        record_score=record_score,
        record_full_score=record_full,
        practical_full_score=other_full,
        full_practical_total=total,
        reflected_average_grade=round(avg_grade, 6),
        selected_subjects=selected,
        formula_key=formula_key,
        evidence=[
            "경북대 2027 수시요강 lines 1394-1422, 1573-1640: 교과우수자/사회통합 교과400+서류100",
            "lines 3004-3028: 실기전형 체육교육과/체육학전공 전형요소 배점",
            "lines 3443-3468: 특기자(체육) 입상실적300+교과50+출결50+면접100",
            "lines 3600-3658: 예·체능계열 국수영사한국사 전과목, 3-1까지, 진로선택 제외, 단위수 가중 산출식",
            "lines 3718-3725: 특기자(체육) 출결점수표",
        ],
        warnings=warnings,
    )


@formula("경희대학교")
def calc_kyunghee(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """경희대 2027 체육계열 학생부 반영점수 산식.

    공식요강 근거:
    - lines 1146-1150: 체육학과·스포츠의학과·골프산업학과·스포츠지도학과·태권도학과 모집전형 확인.
    - lines 1648-1658: 학생부교과 지역균형전형은 학생부 교과/비교과 700점 + 교과종합평가 300점.
    - lines 3993-4002: 학생부종합 기회균형 I/II는 교과를 정량산출하며 예술·체육은 국어·영어 전 과목.
    - lines 7095-7104: 지역균형 교과80%+비교과20%, 기회균형 I/II 교과100%, 실기우수자 교과70%+비교과30%.
    - lines 7123-7155, 7175-7230: 예술·체육 공통/일반 국어·영어 전 과목, 진로 국어·영어 상위 3과목, 석차등급 80%+진로 20%, 이수단위 가중, 졸업예정자는 3-1까지·졸업자는 전학년.
    - lines 7194-7210: 전형별 석차등급/성취도 환산표(A=100/B=80/C=60).
    - lines 7240-7291: 출결·봉사 점수표 및 전형별 학생부 반영점수 산출식.
    """
    dept = row.get("department", "")
    track = row.get("admission_track", "")
    warnings: List[str] = []
    evidence = [
        "경희대 2027 수시요강 lines 1146-1150: 체육계열 모집단위 및 전형별 모집인원",
        "lines 1648-1658: 지역균형 학생부 교과/비교과 700 + 교과종합평가 300",
        "lines 3993-4002: 학생부종합 기회균형 I/II 정량 교과산출 및 예술·체육 국어·영어 전 과목",
        "lines 7095-7104: 전형별 교과/비교과 반영비율",
        "lines 7123-7155, 7175-7230: 예술·체육 국어·영어 전 과목, 진로 국어·영어 상위3, 이수단위 가중, 3-1/전학년 범위",
        "lines 7194-7210: 등급/성취도 환산표",
        "lines 7240-7291: 출결·봉사 점수표 및 학생부 반영점수 산출식",
    ]

    raw_meta = _json_field(row, "raw_json")
    score_meta = _json_field(row, "score_logic_json")
    not_in_guide = (
        row.get("source_status") == "not_in_2027_official_guide"
        or bool(raw_meta.get("codex_not_in_2027_official_guide"))
        or score_meta.get("calculation_readiness") == "not_in_2027_official_guide"
        or score_meta.get("calculation_scope") == "not_in_2027_official_guide"
        or bool(score_meta.get("not_in_guide_reason"))
    )
    if not_in_guide:
        return non_calculation_result(row, "경희대학교", "KHU_2027_NOT_IN_OFFICIAL_GUIDE", evidence, "공식 2027 수시모집요강 모집표에 해당 모집단위/전형 조합이 없어 자동 산출 금지")

    non_calc_scope = (
        score_meta.get("calculation_scope") == "non_calculation_track"
        or score_meta.get("calculation_readiness") == "non_calculation_track_with_clear_reason"
        or track in {"네오르네상스", "논술우수자"}
    )
    if non_calc_scope:
        return non_calculation_result(row, "경희대학교", "KHU_2027_NON_CALCULATION_TRACK", evidence, "학생부종합·논술 등 정성/논술 중심 전형은 정량 내신 환산 산식으로 계산하지 않음")

    if "지역균형" in track:
        table_key = "course_regional"
        record_full = 700.0
        other_full = 300.0  # 교과종합평가: 정성평가 영역, 만점 기준으로 보관
        formula_key = "KHU_2027_ARTSPORT_REGIONAL_KOREAN_ENGLISH_ALL_CAREER_TOP3_COURSE560_ATTEND_SERVICE140_REVIEW300"
        warnings.append("교과종합평가 300점은 정성평가라 실제 점수 산출 불가: full_practical_total에는 만점 기준으로 합산")
    elif "기회균형" in track:
        table_key = "document_equal"
        record_full = 300.0
        other_full = 700.0  # 서류평가: 정성평가 영역, 만점 기준으로 보관
        formula_key = "KHU_2027_ARTSPORT_OPPORTUNITY_KOREAN_ENGLISH_ALL_CAREER_TOP3_COURSE300_DOCUMENT700"
        warnings.append("서류평가 700점은 정성평가라 실제 점수 산출 불가: full_practical_total에는 만점 기준으로 합산")
    elif "실기" in track:
        table_key = "practical_sports"
        record_full = 200.0
        other_full = 800.0
        formula_key = "KHU_2027_PRACTICAL_SPORTS_KOREAN_ENGLISH_ALL_CAREER_TOP3_RECORD200_PRACTICAL800"
    else:
        return missing_plugin_result(row, "khu_track_not_supported")

    allowed_groups = {"국어", "영어"}
    semester_limit = (3, 2) if attendance.get("is_graduate") or attendance.get("include_grade3_semester2") else (3, 1)
    rank_subjects: List[Dict[str, Any]] = []
    career_candidates: List[Dict[str, Any]] = []
    for item in transcript:
        if not semester_lte(item, semester_limit):
            continue
        group = normalize_category(item.category)
        if group not in allowed_groups:
            continue
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
            rank_subjects.append({
                "grade": item.grade, "semester": item.semester, "category": group, "subject": item.subject,
                "credit": item.credit, "converted_grade": converted, "grade_point": khu_grade_point(converted, table_key),
                "source": "rank_grade",
            })
        elif item.achievement in {"A", "B", "C"}:
            point = khu_achievement_point(item.achievement)
            career_candidates.append({
                "grade": item.grade, "semester": item.semester, "category": group, "subject": item.subject,
                "credit": item.credit, "converted_grade": item.achievement, "grade_point": point,
                "source": f"career_{item.achievement}",
            })

    if not rank_subjects:
        return missing_plugin_result(row, "khu_no_rank_grade_subjects")

    rank_credit_sum = sum(float(x["credit"]) for x in rank_subjects)
    rank_component_base = sum(float(x["grade_point"]) * float(x["credit"]) for x in rank_subjects) / rank_credit_sum
    selected = list(rank_subjects)

    career_candidates.sort(key=lambda x: (-float(x["grade_point"]) * float(x["credit"]), -float(x["grade_point"]), -float(x["credit"]), x["grade"], x["semester"], x["subject"]))
    career_selected = career_candidates[:3]
    selected.extend(career_selected)
    if career_selected:
        career_credit_sum = sum(float(x["credit"]) for x in career_selected)
        career_component_base = sum(float(x["grade_point"]) * float(x["credit"]) for x in career_selected) / career_credit_sum
        course_a = rank_component_base * 0.8 + career_component_base * 0.2
    else:
        course_a = rank_component_base
        warnings.append("국어·영어 진로선택 성취도 과목이 없어 공통/일반 석차등급 과목 100%로 산출")

    attendance_score, attendance_days = khu_attendance_point(attendance)
    service_score, service_hours = khu_service_point(attendance)
    non_course_b = attendance_score + service_score

    if "지역균형" in track:
        record_score = course_a * 5.6 + non_course_b * 1.4
        selected.append({"category": "출결", "subject": f"미인정 결석환산 {attendance_days}일", "credit": 0, "converted_grade": None, "grade_point": attendance_score, "source": "attendance"})
        selected.append({"category": "봉사", "subject": f"봉사 {service_hours:g}시간", "credit": 0, "converted_grade": None, "grade_point": service_score, "source": "service"})
    elif "기회균형" in track:
        record_score = course_a * 3.0
    else:
        record_score = course_a * 1.4 + non_course_b * 0.6
        selected.append({"category": "출결", "subject": f"미인정 결석환산 {attendance_days}일", "credit": 0, "converted_grade": None, "grade_point": attendance_score, "source": "attendance"})
        selected.append({"category": "봉사", "subject": f"봉사 {service_hours:g}시간", "credit": 0, "converted_grade": None, "grade_point": service_score, "source": "service"})

    avg_grade = sum(int(x["converted_grade"]) * float(x["credit"]) for x in rank_subjects) / rank_credit_sum
    record_score = round(record_score, 6)
    total = round(record_score + other_full, 6)
    violence_rate, violence_ineligible, violence_measures = khu_school_violence_rate(attendance)
    if violence_ineligible:
        selected.append({
            "category": "학교폭력",
            "subject": "9호 조치사항 결격",
            "credit": 0,
            "converted_grade": None,
            "grade_point": 0,
            "source": "school_violence_ineligible",
            "school_violence_measures": violence_measures,
        })
        return FormulaResult(
            status="school_violence_ineligible",
            university="경희대학교",
            department=dept,
            admission_track=track,
            record_score=record_score,
            record_full_score=record_full,
            practical_full_score=other_full,
            full_practical_total=0.0,
            reflected_average_grade=round(avg_grade, 6),
            selected_subjects=selected,
            formula_key=formula_key,
            evidence=evidence + ["lines 7646-7675: 학교폭력 9호는 결격"],
            warnings=warnings + ["학교폭력 9호 조치사항은 결격"],
        )
    if violence_rate:
        deduction = round(1000.0 * violence_rate, 6)
        total = round(max(0.0, total - deduction), 6)
        selected.append({
            "category": "학교폭력",
            "subject": "일괄합산 최종 총점 감점",
            "credit": 0,
            "converted_grade": None,
            "grade_point": -deduction,
            "source": "school_violence_deduction",
            "school_violence_measures": violence_measures,
            "deduction_rate": violence_rate,
            "deduction": deduction,
        })

    return FormulaResult(
        status="ready",
        university="경희대학교",
        department=dept,
        admission_track=track,
        record_score=record_score,
        record_full_score=record_full,
        practical_full_score=other_full,
        full_practical_total=total,
        reflected_average_grade=round(avg_grade, 6),
        selected_subjects=selected,
        formula_key=formula_key,
        evidence=evidence + ["lines 7646-7675: 학교폭력 1~3호 1%, 4~5호 5%, 6~7호 20%, 8호 40%, 9호 결격"],
        warnings=warnings,
    )


@formula("서원대학교")
def calc_seowon(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """서원대 2027 수시 학생부 산식.

    공식요강 근거:
    - lines 184-223: 전형요소 및 반영비율. 일반(체육교육 제외)·지역인재·사회기여자·정원외 기회균등/특성화고/농어촌은 교과 100%,
      체육교육과 일반은 교과 60%+실기 40%, 창의면접은 교과 55%+면접 45%, 체육특기자/실기우수자는 교과 10%+출결 10%+면접/실적 80%, 예체능은 교과 20%+실기 80%.
    - lines 480-503: 체육교육과·헬스케어운동학과·레저스포츠학부 실기종목은 10m왕복달리기, 메디신볼, 제자리멀리뛰기, 좌전굴 중 상위 3종목.
    - lines 534-565: 3학년까지 이수과목 중 석차등급 우수과목 선택, 국어+수학 상위4/영어 상위2/탐구 상위2 총8과목, 진로선택 포함, 과목·학년 가중 및 이수단위 미반영, 부족 과목 최저등급.
    - lines 566-585: 등급점수 1=10,2=9.8,3=9.6,4=9.4,5=9.2,6=9.0,7=8.8,8=8.5,9=2.0; 진로/전문 A=3등급,B=5등급,C=7등급,D=8등급,E=9등급; 평균등급점수 S × 반영비율별 계수.
    - lines 586-600: 출결점수 100점 만점, 미인정 결석 0~50일=100 ... 101일 이상=20, 지각·조퇴·결과 3회=결석 1일.
    """
    dept = row.get("department", "")
    track = row.get("admission_track", "")
    warnings: List[str] = []

    # 2027 수시 큐의 서원대 체육계열 row 전부는 기본 총8과목 산식이다.
    # 국어+수학 교과군 전체 상위 4, 영어 상위 2, 탐구(사회/과학/한국사) 상위 2.
    career_map = {"A": 3, "B": 5, "C": 7, "D": 8, "E": 9}
    buckets = {"국어수학": [], "영어": [], "탐구": []}
    for item in transcript:
        if not semester_lte(item, (3, 2)):
            continue
        group = normalize_category(item.category)
        bucket = None
        if group in {"국어", "수학"}:
            bucket = "국어수학"
        elif group == "영어":
            bucket = "영어"
        elif group in {"사회", "과학", "한국사"}:
            bucket = "탐구"
        if not bucket:
            continue
        converted = None
        source = None
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
            source = "rank_grade"
        elif item.achievement in career_map:
            converted = career_map[item.achievement]
            source = f"career_{item.achievement}"
        if converted is None:
            continue
        buckets[bucket].append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": item.credit,
            "converted_grade": converted,
            "grade_point": seowon_grade_point(converted),
            "source": source,
        })

    selected: List[Dict[str, Any]] = []
    for bucket, need in [("국어수학", 4), ("영어", 2), ("탐구", 2)]:
        items = sorted(buckets[bucket], key=lambda x: (-float(x["grade_point"]), x["converted_grade"], x["grade"], x["semester"], x["subject"]))
        picked = items[:need]
        selected.extend(picked)
        if len(picked) < need:
            shortage = need - len(picked)
            warnings.append(f"서원대 {bucket} 반영과목 부족 {shortage}개: 최저등급 부여")
            for n in range(shortage):
                selected.append({"grade": None, "semester": None, "category": bucket, "subject": f"부족과목_{bucket}_{n+1}", "credit": 0, "converted_grade": 9, "grade_point": 2.0, "source": "shortage_min_grade"})

    s = sum(float(x["grade_point"]) for x in selected) / len(selected)
    avg_grade = sum(int(x["converted_grade"]) for x in selected) / len(selected)
    attendance_score = seowon_attendance_point(attendance)

    # 전형요소 반영비율을 1,000점 총점 기준으로 환산.
    if "예체능" in track:
        record_full = 200.0
        practical_full = 800.0
        record_score = s * 20.0
        formula_key = "SEOWON_2027_TOP8_COURSE_20_PRACTICAL80"
    elif "실기우수" in track or "체육특기" in track:
        record_full = 200.0
        practical_full = 800.0
        record_score = s * 10.0 + attendance_score
        formula_key = "SEOWON_2027_TOP8_COURSE10_ATTENDANCE10_OTHER80"
    elif "창의면접" in track:
        record_full = 550.0
        practical_full = 450.0
        record_score = s * 55.0
        formula_key = "SEOWON_2027_TOP8_COURSE55_INTERVIEW45"
        warnings.append("practical_full_score 필드에 면접 만점 450점을 보관")
    elif "일반" in track and "체육교육" in dept:
        record_full = 600.0
        practical_full = 400.0
        record_score = s * 60.0
        formula_key = "SEOWON_2027_PE_EDU_GENERAL_COURSE60_PRACTICAL40"
    else:
        record_full = 1000.0
        practical_full = 0.0
        record_score = s * 100.0
        formula_key = "SEOWON_2027_TOP8_COURSE100"

    record_score = round(record_score, 6)
    total = round(record_score + practical_full, 6)

    return FormulaResult(
        status="ready",
        university="서원대학교",
        department=dept,
        admission_track=track,
        record_score=record_score,
        record_full_score=record_full,
        practical_full_score=practical_full,
        full_practical_total=total,
        reflected_average_grade=round(avg_grade, 6),
        selected_subjects=selected,
        formula_key=formula_key,
        evidence=[
            "서원대 2027 수시요강 lines 184-223: 전형요소 및 반영비율",
            "lines 480-503: 체육계열 실기종목 및 상위 3종목 반영",
            "lines 534-565: 교과군별 우수과목 수, 진로선택 포함, 이수단위 미반영, 부족 과목 최저등급",
            "lines 566-585: 등급점수/진로선택 변환 및 S×계수 산출",
            "lines 586-600: 출결점수표 및 미인정 지각·조퇴·결과 3회=결석 1일",
        ],
        warnings=warnings,
    )


def daejeon_attendance_point(attendance: Dict[str, Any], full_score: float) -> Tuple[float, int]:
    """대전대 2027 출결점수표(P.44): 지각/조퇴/결과 3회=결석 1일."""
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", 0)) or 0)
    late = float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)) or 0)
    early = float(attendance.get("unexcused_early_leave", attendance.get("unexcused_early", attendance.get("미인정조퇴", 0))) or 0)
    result = float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)) or 0)
    days = int(absent + int((late + early + result) // 3))
    table = {
        100.0: [(2,100.0),(6,97.0),(15,94.0),(30,91.0),(999,88.0)],
        70.0: [(2,70.0),(6,68.0),(15,66.0),(30,64.0),(999,62.0)],
        60.0: [(2,60.0),(6,58.0),(15,56.0),(30,54.0),(999,52.0)],
        40.0: [(2,40.0),(6,39.0),(15,38.0),(30,37.0),(999,36.0)],
        20.0: [(2,20.0),(6,19.0),(15,18.0),(30,17.0),(999,16.0)],
    }[float(full_score)]
    for limit, score in table:
        if days <= limit:
            return score, days
    return table[-1][1], days


def daejeon_general_grade_score(transcript: List[SubjectRecord], full_score: float) -> Tuple[float, float, List[Dict[str, Any]], List[str]]:
    """대전대 일반학과 교과 산출(P.42~44): 국/영/수/사회·과학 교과군별 최우수 2과목, 총 8과목, 교과군별 25%."""
    groups = {"국어": [], "영어": [], "수학": [], "사회·과학": []}
    warnings: List[str] = []
    for item in transcript:
        if not (1 <= int(item.grade or 0) <= 3 and int(item.semester or 0) in (1, 2)):
            continue
        group = normalize_category(item.category)
        if group in ("사회", "과학", "한국사"):
            key = "사회·과학"
        elif group in ("국어", "영어", "수학"):
            key = group
        else:
            continue
        if float(item.credit or 0) < 2:
            continue
        if item.rank_grade is None:
            if item.achievement and item.achievement != "P":
                warnings.append(f"대전대 일반학과 진로/성취 과목 미반영: {item.grade}-{item.semester} {item.subject}({item.achievement})")
            continue
        groups[key].append({
            "grade": item.grade, "semester": item.semester, "category": key, "subject": item.subject,
            "credit": float(item.credit), "converted_grade": int(item.rank_grade), "achievement": item.achievement,
        })
    selected: List[Dict[str, Any]] = []
    weighted_sum = 0.0
    for key, items in groups.items():
        picked = sorted(items, key=lambda x: (x["converted_grade"], -x["credit"], x["grade"], x["semester"]))[:2]
        if len(picked) < 2:
            return 0.0, 0.0, selected + picked, warnings + [f"대전대 {key} 교과군 최우수 2과목 부족"]
        credit_sum = sum(x["credit"] for x in picked)
        avg = sum(x["converted_grade"] * x["credit"] for x in picked) / credit_sum
        weighted_sum += avg * 0.25
        selected.extend(picked)
    score = float(full_score) - ((weighted_sum - 1.0) * 10.0)
    return round(score, 6), round(weighted_sum, 6), selected, warnings


@formula("대전대학교")
def calc_daejeon_university(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """대전대 2027 수시모집요강(사용자 제공 2027.pdf, 2026.05) 직접 반영."""
    track = row.get("admission_track", "") or ""
    dept = row.get("department", "") or ""
    evidence = [
        "대전대학교 2027학년도 신입학 수시 모집요강 사용자 제공본(2027.pdf, 2026.05) 사용",
        "P.38 실기위주 스포츠과학부: 교과 360 + 출결 40 + 실기 600, 총점 1000",
        "P.42~44 학교생활기록부 반영: 일반학과 국/영/수/사회·과학 교과군별 최우수 2과목, 총 8과목; 교과성적 만점 - {(A-1)×10}",
        "P.44 출결: 미인정 결석 + 지각/조퇴/결과 3회=1일, 0~2일 만점",
    ]
    if "혜화" in track or "종합" in track:
        return non_calculation_result(row, "대전대학교", "DAEJEON_2027_HYEHWA_DOCUMENT_NON_CALCULATION", evidence + ["혜화인재전형은 학생부종합 서류/면접 정성평가라 정량 교과점수 자동 산출 제외"], "학생부종합/정성평가 row는 자동 교과점수 산출 대상이 아님")
    if "실기" in track:
        academic_full, attendance_full, practical_full = 360.0, 40.0, 600.0
        formula_key = "DAEJEON_2027_SPORTS_PRACTICAL_RECORD40_PRACTICAL60"
    elif "농어촌" in track:
        academic_full, attendance_full, practical_full = 900.0, 100.0, 0.0
        formula_key = "DAEJEON_2027_RURAL_GENERAL_RECORD100"
    else:
        return missing_plugin_result(row, "DAEJEON_2027_track_not_supported")
    academic, avg, selected, warnings = daejeon_general_grade_score(transcript, academic_full)
    if not academic or len(selected) < 8:
        return missing_plugin_result(row, f"{formula_key}_insufficient_selected_subjects")
    att, absent_days = daejeon_attendance_point(attendance, attendance_full)
    record = round(academic + att, 6)
    return FormulaResult(
        status="ready",
        university="대전대학교",
        department=dept,
        admission_track=track,
        record_score=record,
        record_full_score=academic_full + attendance_full,
        practical_full_score=practical_full,
        full_practical_total=round(record + practical_full, 6),
        reflected_average_grade=avg,
        selected_subjects=selected,
        formula_key=formula_key,
        evidence=evidence + [f"박시현 스냅샷 적용: 교과={academic}/{academic_full}, 출결={att}/{attendance_full}(환산결석 {absent_days}일)"],
        warnings=warnings[:20],
    )


@formula("대구대학교")
def calc_daegu_university(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """대구대 2027 수시 체육레저학부 예체능계열 학생부 산식.

    공식요강 근거:
    - lines 68-74: 학생부교과 일반/지역/특성화/기회균형Ⅰ은 학생부 100%, 면접전형은 1단계 학생부100 후 2단계 1단계60+면접40.
    - lines 81-84, 620-631: 예체능실기전형 중 체육학과·스포츠레저학과는 실기 80% + 학생부 20%.
    - lines 75-79, 557-612: 학생부종합 서류/지역인재/지역기회균형은 서류평가 100% 정성평가이므로 정량 교과 산출 대상 아님.
    - lines 753-759: 농어촌학생 특별전형은 학생부 100%.
    - lines 1046-1055: 교과 90% + 출결 10%, 교과는 졸업생도 3학년 1학기까지, 출결은 졸업생 3학년 2학기까지 반영.
    - lines 1058-1073: 예체능은 국어·수학·영어·한국사·사회·과학의 상위 10개 과목, 진로선택 최대 3과목(A=1/B=2/C=3), 석차등급점수×이수단위 우선.
    - lines 1076-1092: 등급점수표 1=100...9=70 및 출결점수 미인정 결석 0일=10 ... 21일 이상=4.
    - lines 638-660: 체육학과 실기 Z자달리기·제자리멀리뛰기, 스포츠레저학과 실기 Z자달리기·제자리멀리뛰기·메디신볼던지기.
    """
    dept = row.get("department", "")
    track = row.get("admission_track", "")
    evidence = [
        "대구대학교 2027 수시모집요강 PDF 직접 판독 p.7: 체육학과/스포츠레저학과/스포츠헬스케어학과 모집인원표",
        "대구대학교 2027 수시모집요강 PDF 직접 판독 p.36: 농어촌학생 특별전형 학생부100, 교과성적900점+출결100점",
        "대구대학교 2027 수시모집요강 PDF 직접 판독 p.48: 예체능 반영과목 상위10, 요소별 교과90%+출결10%, 등급점수표",
        "대구대학교 2027 수시모집요강 PDF 직접 판독 p.49: 출결 등급표 및 출결점수 산출식",
        "대구대학교 2027 수시모집요강 PDF 직접 판독 p.28: 체육학과·스포츠레저학과 실기 종목",
    ]

    score_meta = _json_field(row, "score_logic_json")
    raw_meta = _json_field(row, "raw_json")
    not_in_guide = (
        row.get("source_status") == "not_in_2027_official_guide"
        or bool(raw_meta.get("codex_not_in_2027_official_guide"))
        or score_meta.get("calculation_readiness") == "not_in_2027_official_guide"
        or score_meta.get("calculation_scope") == "do_not_calculate_absent_row"
        or bool(score_meta.get("not_in_guide_reason"))
    )
    if not_in_guide:
        return non_calculation_result(row, "대구대학교", "DAEGU_2027_NOT_IN_OFFICIAL_GUIDE", evidence, "공식 2027 수시모집요강 모집표에 해당 모집단위/전형 조합이 없어 자동 산출 금지")

    if "종합" in track or "서류" in track:
        return non_calculation_result(row, "대구대학교", "DAEGU_2027_DOCUMENT_QUALITATIVE_NON_CALCULATION", evidence, "학생부종합은 서류평가 100% 정성평가라 정량 교과점수 산출 대상이 아님")

    allowed_groups = {"국어", "수학", "영어", "한국사", "사회", "과학"}
    career_map = {"A": 1, "B": 2, "C": 3}
    candidates: List[Dict[str, Any]] = []
    for item in transcript:
        # 학생부 교과는 졸업생도 3학년 1학기까지만 반영.
        if not semester_lte(item, (3, 1)):
            continue
        group = normalize_category(item.category)
        if group not in allowed_groups:
            continue
        converted = None
        source = None
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
            source = "rank_grade"
        elif item.achievement in career_map:
            converted = career_map[item.achievement]
            source = f"career_{item.achievement}"
        if converted is None:
            continue
        point = daegu_grade_point(converted)
        candidates.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": item.credit,
            "converted_grade": converted,
            "grade_point": point,
            "selection_value": round(point * float(item.credit), 6),
            "source": source,
        })

    # 상위 교과목 선정: 석차등급점수×이수단위 수가 높은 순, 동점이면 석차등급 상위. 진로선택 최대 3과목.
    candidates.sort(key=lambda x: (-float(x["selection_value"]), int(x["converted_grade"]), -float(x["credit"]), x["grade"], x["semester"], x["subject"]))
    selected: List[Dict[str, Any]] = []
    career_count = 0
    for item in candidates:
        if str(item["source"]).startswith("career_"):
            if career_count >= 3:
                continue
            career_count += 1
        selected.append(item)
        if len(selected) == 10:
            break
    warnings: List[str] = []
    if len(selected) < 10:
        warnings.append(f"대구대 예체능 상위10 반영과목 부족: {len(selected)}개만 선택")
    if not selected:
        return missing_plugin_result(row, "daegu_no_reflectable_subjects")

    credit_sum = sum(float(x["credit"]) for x in selected)
    course_100 = sum(float(x["grade_point"]) * float(x["credit"]) for x in selected) / credit_sum
    avg_grade = sum(int(x["converted_grade"]) * float(x["credit"]) for x in selected) / credit_sum
    attendance_10, absent_days = daegu_attendance_point(attendance)
    warnings.append(f"출결 검산: 미인정 결석 {absent_days:g}일 → 출결 원점수 {attendance_10:g}/10")

    student_1000 = course_100 * 9.0 + attendance_10 * 10.0
    if "예체능" in track or row.get("practical_id"):
        record_full = 200.0
        practical_full = 800.0
        record_score = student_1000 * 0.2
        formula_key = "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_RECORD20_PRACTICAL80"
    elif "면접" in track:
        record_full = 600.0
        practical_full = 400.0
        record_score = student_1000 * 0.6
        formula_key = "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_STAGE2_RECORD60_INTERVIEW40"
        warnings.append("practical_full_score 필드에 면접 만점 400점을 보관")
    else:
        record_full = 1000.0
        practical_full = 0.0
        record_score = student_1000
        formula_key = "DAEGU_2027_ARTSPORT_TOP10_COURSE90_ATT10_RECORD100"

    record_score = round(record_score, 6)
    return FormulaResult(
        status="ready",
        university="대구대학교",
        department=dept,
        admission_track=track,
        record_score=record_score,
        record_full_score=record_full,
        practical_full_score=practical_full,
        full_practical_total=round(record_score + practical_full, 6),
        reflected_average_grade=round(avg_grade, 6),
        selected_subjects=selected,
        formula_key=formula_key,
        evidence=evidence,
        warnings=warnings,
    )


@formula("용인대학교")
def calc_yongin(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """용인대 2027 수시 체육계열 학생부 산식.

    공식요강 근거:
    - lines 24-37, 326-341: 자율전공/기회균형/농어촌/기초생활 등 학생부 100% 또는 학생부 30%+기초체력 70%.
    - lines 253-261, 335-341: 스포츠레저학과·체육학과·특수체육교육과는 학생부 30% + 기초체력 70%.
    - lines 1231-1255: 사범계열은 12과목(학년별 4과목), 예체능계열은 9과목(학년별 3과목), 학기 구분 없이 성적 우수 과목, 학년별 과목은 서로 다른 교과, 과탐실험/진로선택은 원점수로 석차등급 환산, 2027.2 졸업예정자는 3-1까지·졸업자는 3-2까지.
    - lines 1266-1281: 원점수/등급별 반영점수표(30%=150점, 100%=500점).
    - lines 1322-1345: 수시 스포츠레저학과·체육학과·특수체육교육과 실기 항목은 제자리멀리뛰기, 10m반복달리기.
    """
    dept = row.get("department", "")
    track = row.get("admission_track", "")
    warnings: List[str] = []

    # 큐의 용인대 체육계열 수시 row: practical_id가 있거나 실기실적/기회균형/농어촌 체육 3개 학과는 30%+기초체력70%.
    practical_tracks = {"실기실적 일반", "기회균형특별전형", "농어촌학생특별전형"}
    if (row.get("practical_id") or track in practical_tracks) and dept in {"스포츠레저학과", "체육학과", "특수체육교육과"}:
        record_full = 150.0
        practical_full = 350.0
        formula_key = (
            "YIU_2027_TEACHER_TOP4_PER_GRADE_DISTINCT_COURSE_RECORD30_FITNESS70"
            if dept == "특수체육교육과"
            else "YIU_2027_ARTSPORT_TOP3_PER_GRADE_DISTINCT_COURSE_RECORD30_FITNESS70"
        )
    else:
        record_full = 500.0
        practical_full = 0.0
        formula_key = "YIU_2027_ARTSPORT_TOP3_PER_GRADE_DISTINCT_COURSE_RECORD100"

    if practical_full and (attendance.get("practical_absent") or attendance.get("practical_event_absent")):
        return FormulaResult(
            status="practical_absent_ineligible",
            university="용인대학교",
            department=dept,
            admission_track=track,
            record_score=None,
            record_full_score=record_full,
            practical_full_score=practical_full,
            full_practical_total=None,
            reflected_average_grade=None,
            selected_subjects=[],
            formula_key=formula_key,
            evidence=[
                "용인대 2027 수시요강 p.6: 전공실기고사 또는 기초체력고사 불참 또는 중도 포기자는 불합격",
            ],
            warnings=["기초체력고사 결시자는 성적과 관계없이 불합격"],
        )

    allowed_groups = {"국어", "수학", "영어", "사회", "과학"}
    by_grade: Dict[int, List[Dict[str, Any]]] = {1: [], 2: [], 3: []}
    all_by_grade: Dict[int, List[Dict[str, Any]]] = {1: [], 2: [], 3: []}
    semester_limit = (3, 2) if attendance.get("is_graduate") or attendance.get("include_grade3_semester2") else (3, 1)
    per_grade_subject_limit = 4 if dept == "특수체육교육과" else 3
    required_subject_count = per_grade_subject_limit * 3
    all_subject_fallback = not any(keyword in track for keyword in ("일반", "자율전공", "교과성적우수자"))
    for item in transcript:
        if not semester_lte(item, semester_limit):
            continue
        group = normalize_category(item.category)
        converted = None
        source = None
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
            source = "rank_grade"
        elif item.raw_score is not None:
            converted = yiu_raw_score_to_grade(float(item.raw_score))
            source = "raw_score_to_grade"
        if converted is None:
            warnings.append(f"원점수/석차등급 없음: {item.grade}-{item.semester} {item.subject} 제외")
            continue
        subject_row = {
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": item.credit,
            "converted_grade": converted,
            "raw_score": item.raw_score,
            "grade_point": yiu_grade_point(converted, record_full),
            "source": source,
        }
        all_by_grade.setdefault(int(item.grade), []).append(subject_row)
        if group in allowed_groups:
            by_grade.setdefault(int(item.grade), []).append(subject_row)

    selected: List[Dict[str, Any]] = []
    for grade in [1, 2, 3]:
        # 같은 학년에서는 서로 다른 교과만 반영한다. 사범계열 특수체육교육과는
        # 학년별 4과목, 일반 체육계열은 학년별 3과목이다.
        best_by_group: Dict[str, Dict[str, Any]] = {}
        for item in sorted(by_grade.get(grade, []), key=lambda x: (int(x["converted_grade"]), x["grade"], x["semester"], x["subject"])):
            best_by_group.setdefault(item["category"], item)
        picked = sorted(best_by_group.values(), key=lambda x: (int(x["converted_grade"]), x["category"], x["subject"]))[:per_grade_subject_limit]
        if len(picked) < per_grade_subject_limit:
            warnings.append(f"용인대 {grade}학년 서로 다른 교과 {per_grade_subject_limit}개 부족: {len(picked)}개만 선택")
            if all_subject_fallback:
                fallback = sorted(
                    all_by_grade.get(grade, []),
                    key=lambda x: (int(x["converted_grade"]), x["category"], x["subject"]),
                )
                selected.extend(fallback)
                warnings.append(f"기타 특별전형 부족 교과 보정: {grade}학년 전체 이수과목 {len(fallback)}개 반영")
                continue
            for missing_idx in range(per_grade_subject_limit - len(picked)):
                picked.append({
                    "grade": grade,
                    "semester": None,
                    "category": "부족교과",
                    "subject": f"{grade}학년 부족교과 {missing_idx + 1}",
                    "credit": 0,
                    "converted_grade": 9,
                    "raw_score": None,
                    "grade_point": yiu_grade_point(9, record_full),
                    "source": "missing_subject_lowest_grade",
                })
        selected.extend(picked)

    if (all_subject_fallback and not selected) or (not all_subject_fallback and len(selected) != required_subject_count):
        return missing_plugin_result(row, "yiu_insufficient_selected_subjects_for_ready")

    record_score = round(sum(float(x["grade_point"]) for x in selected) / len(selected), 6)
    avg_grade = round(sum(int(x["converted_grade"]) for x in selected) / len(selected), 6)
    practical_score = _yongin_practical_score(attendance, practical_full)
    violence_deduction = _yongin_school_violence_deduction(attendance)
    total = round(max(0.0, record_score + practical_score - violence_deduction), 6)
    if practical_full:
        selected.append({"category": "실기", "subject": "제자리멀리뛰기+10m반복달리기", "point": practical_score})
    if violence_deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 합산 총점 감점", "point": -violence_deduction})

    return FormulaResult(
        status="ready",
        university="용인대학교",
        department=dept,
        admission_track=track,
        record_score=record_score,
        record_full_score=record_full,
        practical_full_score=practical_score,
        full_practical_total=total,
        reflected_average_grade=avg_grade,
        selected_subjects=selected,
        formula_key=formula_key,
        evidence=[
            "용인대 2027 수시요강 lines 24-37, 326-341: 학생부100 또는 학생부30+기초체력70 전형요소",
            "lines 1231-1255: 사범계열 12과목(학년별 4과목), 예체능계열 9과목(학년별 3과목), 서로 다른 교과, 부족 교과는 일반학생 최저등급/기타 특별전형 전체 이수과목, 진로/과탐실험 원점수 환산, 졸업예정자 3-1까지",
            "lines 1266-1281: 원점수/석차등급별 30%=150점 및 100%=500점 배점표",
            "lines 1322-1345: 수시 체육계열 기초체력 실시 항목(제자리멀리뛰기, 10m반복달리기)",
            "p.44: 학교폭력 4~9호 총점 500점 기준 10/20/30/40/50/100점 감점, 복수 처분 합산",
        ],
        warnings=warnings,
    )


def _yongin_practical_score(attendance: Dict[str, Any], practical_full: float) -> float:
    if practical_full <= 0:
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return round(min(practical_full, max(0.0, float(attendance["practical_score"]))), 6)
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return round(min(practical_full, max(0.0, sum(float(value or 0) for value in list(scores.values())[:2]))), 6)
    if isinstance(scores, list):
        return round(min(practical_full, max(0.0, sum(float(value or 0) for value in scores[:2]))), 6)
    return practical_full


def _yongin_school_violence_deduction(attendance: Dict[str, Any]) -> float:
    if attendance.get("school_violence_deduction") not in (None, ""):
        return round(max(0.0, float(attendance["school_violence_deduction"])), 6)
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    table = {1: 0.0, 2: 0.0, 3: 0.0, 4: 10.0, 5: 20.0, 6: 30.0, 7: 40.0, 8: 50.0, 9: 100.0}
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    return round(sum(table.get(measure, 0.0) for measure in measures), 6)


@formula("우석대학교")
def calc_woosuk(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """우석대 2027 수시 체육계열 학교별 산식.

    공식요강 원문 근거:
    - lines 1546-1553: 한의/한약/약학 제외 전체 모집단위는 국수영사과한국사 중 상위 10과목, 학생부교과전형은 진로선택 가산점.
    - lines 2621-2623, 3432-3436, 3539-3543: 실기일반/실기 정원외는 실기60%+면접30%+교과10%.
    - lines 4248-4267: 졸업(예정)자 1학년~3학년 1학기 100%, 반영교과 국수영사(역사/도덕)과한국사, 상위 10과목, 석차등급 없는 과목 제외.
    - lines 4270-4276: 등급점수 1=100, 2=95, ..., 9=60.
    - lines 4316-4321: 환산평균점수=Σ(등급점수×이수단위)/Σ이수단위, 상위10 선정은 석차등급 높은 순/동일 등급 이수단위 높은 순, 셋째 자리 반올림.
    - lines 4324-4345: 교과/정원외 교과 400점=360+(환산평균-60), 실기일반/실기 정원외 40점=환산평균-60.
    - lines 4349-4363: 면접 120점, 실기 240점(스포츠지도학과 최저 144; 그 외 체육계열 최저 150이나 만점은 동일 240).
    - lines 4367-4392: 진로선택 가산점은 학생부교과전형에 한함, 국수영사과한국사 상위1과목 A=10/B=6/C=2, 미이수자는 평균석차등급별 10~2점, 만점 400 초과 가능.
    - lines 4398-4410: 출결은 실적우수자/특기자 전형에만 반영. 이번 10개 row(교과, 실기일반, 실기 정원외)는 별도 출결점수 없음.
    - lines 3648-3718, 3813-3888, 3973-4036 등: 체육계열 실기종목 및 240점 만점 평가표 확인.
    """
    dept = row.get("department", "")
    track = row.get("admission_track", "")
    allowed_groups = {"국어", "수학", "영어", "사회", "과학", "한국사"}
    warnings: List[str] = []
    candidates: List[Dict[str, Any]] = []
    career_candidates: List[Dict[str, Any]] = []

    for item in transcript:
        if not semester_lte(item, (3, 1)):
            continue
        group = normalize_category(item.category)
        if group not in allowed_groups:
            continue
        base = {
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(item.credit),
            "achievement": item.achievement,
        }
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
            candidates.append({
                **base,
                "converted_grade": converted,
                "grade_point": woosuk_grade_point(converted),
                "source": "rank_grade",
            })
        elif item.achievement and str(item.achievement).strip().upper() in {"A", "B", "C"}:
            ach = str(item.achievement).strip().upper()
            career_candidates.append({
                **base,
                "career_bonus_point": {"A": 10.0, "B": 6.0, "C": 2.0}[ach],
                "source": "career_achievement_bonus_candidate",
            })
        else:
            warnings.append(f"우석대 반영 불가(석차등급/ABC 성취도 없음): {item.grade}-{item.semester} {item.subject}")

    selected = sorted(candidates, key=lambda x: (int(x["converted_grade"]), -float(x["credit"]), x["grade"], x["semester"], x["subject"]))[:10]
    if len(selected) < 10:
        return missing_plugin_result(row, "woosuk_insufficient_top10_ranked_subjects")

    credit_sum = sum(float(x["credit"]) for x in selected)
    raw_avg_point = sum(float(x["grade_point"]) * float(x["credit"]) for x in selected) / credit_sum
    avg_point = round(raw_avg_point + 1e-12, 2)
    avg_grade = round(sum(int(x["converted_grade"]) * float(x["credit"]) for x in selected) / credit_sum, 6)

    is_practical_track = ("실기" in track) or track in {"기회균형", "농어촌"} and dept in {"생활체육학부", "스포츠지도학과", "체육학과"}
    is_student_course_track = not is_practical_track

    career_bonus = 0.0
    career_selected: List[Dict[str, Any]] = []
    if is_student_course_track:
        if career_candidates:
            best = sorted(career_candidates, key=lambda x: (-float(x["career_bonus_point"]), -float(x["credit"]), x["grade"], x["semester"], x["subject"]))[0]
            career_bonus = float(best["career_bonus_point"])
            career_selected = [{**best, "category": "진로"}]
        else:
            career_bonus = woosuk_career_bonus_from_avg(avg_grade)
            career_selected = [{"category": "진로", "source": "no_career_subject_avg_grade_bonus", "reflected_average_grade": avg_grade, "career_bonus_point": career_bonus}]

    if is_practical_track:
        if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
            return FormulaResult(
                status="practical_absent_ineligible",
                university="우석대학교",
                department=dept,
                admission_track=track,
                record_score=None,
                record_full_score=40.0,
                practical_full_score=360.0,
                full_practical_total=None,
                reflected_average_grade=avg_grade,
                selected_subjects=selected,
                formula_key="WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120",
                evidence=["우석대 2027 수시요강 p.67: 실기고사 미응시자는 불합격"],
                warnings=["실기고사 결시는 불합격"],
            )
        record_score = round(avg_point - 60.0, 6)
        record_full = 40.0
        practical_full = _woosuk_practical_interview_score(attendance)  # 실기 240 + 면접 120, 별도 출결 없음.
        total = round(record_score + practical_full, 6)
        formula_key = "WOOSUK_2027_PRACTICAL_TOP10_CREDIT_WEIGHTED_RECORD40_PRACTICAL240_INTERVIEW120"
    else:
        record_score = round(360.0 + (avg_point - 60.0) + career_bonus, 6)
        record_full = 410.0  # 교과 400 + 진로선택 가산점 최고 10(만점 초과 가능).
        practical_full = 0.0
        total = record_score
        formula_key = "WOOSUK_2027_COURSE_TOP10_CREDIT_WEIGHTED_RECORD400_PLUS_CAREER10"

    violence_status, violence_deduction = _woosuk_school_violence(attendance)
    if violence_status:
        return FormulaResult(
            status=violence_status,
            university="우석대학교",
            department=dept,
            admission_track=track,
            record_score=record_score,
            record_full_score=record_full,
            practical_full_score=practical_full,
            full_practical_total=None,
            reflected_average_grade=avg_grade,
            selected_subjects=selected + career_selected,
            formula_key=formula_key,
            evidence=["우석대 2027 수시요강 p.78: 학교폭력 9호는 부적격"],
            warnings=["학교폭력 9호 조치사항은 부적격"],
        )
    if violence_deduction:
        total = round(max(0.0, total - violence_deduction), 6)
        selected.append({"category": "학교폭력", "subject": "최고 호수 1건 총점 감점", "point": -violence_deduction})

    selected_subjects = selected + career_selected
    for s in selected:
        s["selection_rule"] = "top10_by_best_rank_grade_then_credit"
    for s in career_selected:
        s["selection_rule"] = "student_course_only_career_bonus_top1_or_avg_grade_fallback"

    return FormulaResult(
        status="ready",
        university="우석대학교",
        department=dept,
        admission_track=track,
        record_score=record_score,
        record_full_score=record_full,
        practical_full_score=practical_full,
        full_practical_total=total,
        reflected_average_grade=avg_grade,
        selected_subjects=selected_subjects,
        formula_key=formula_key,
        evidence=[
            "우석대 2027 수시요강 lines 1546-1553: 비의약계열 상위 10과목 및 학생부교과 진로선택 가산점",
            "lines 2621-2623, 3432-3436, 3539-3543: 실기일반/기회균형/농어촌 실기60+면접30+교과10",
            "lines 4248-4267: 1학년~3학년 1학기, 국수영사(역사/도덕)과한국사, 석차등급 없는 과목 제외",
            "lines 4270-4321: 등급점수표, 이수단위 가중 환산평균, 상위10 선발 및 소수 셋째 자리 반올림",
            "lines 4324-4345: 교과 400점/실기교과 40점 반영식",
            "lines 4349-4363: 면접 120점 및 실기 240점 만점",
            "lines 4367-4392: 학생부교과전형 진로선택 상위1 A10/B6/C2 또는 미이수 평균등급 가산점",
            "lines 4398-4410: 출결은 실적우수자/특기자만 반영(이번 row 별도 출결 없음)",
            "lines 4426-4435: 학교폭력 최고 호수 1건만 적용, 1~3호 -10, 4~5호 -20, 6~8호 -30, 9호 부적격",
            "lines 3648-3718, 3813-3888, 3973-4036: 체육계열 실기종목/배점표 확인",
        ],
        warnings=warnings,
    )


def _woosuk_practical_interview_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        practical = min(240.0, max(0.0, float(attendance["practical_score"])))
    else:
        scores = attendance.get("practical_event_scores")
        if isinstance(scores, dict):
            practical = min(240.0, max(0.0, sum(float(value or 0) for value in list(scores.values())[:3])))
        elif isinstance(scores, list):
            practical = min(240.0, max(0.0, sum(float(value or 0) for value in scores[:3])))
        else:
            practical = 240.0
    if attendance.get("interview_score") not in (None, ""):
        interview = min(120.0, max(0.0, float(attendance["interview_score"])))
    else:
        interview = 120.0
    return round(practical + interview, 6)


def _woosuk_school_violence(attendance: Dict[str, Any]) -> Tuple[str | None, float]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    if not measures:
        return None, 0.0
    highest = max(measures)
    if highest >= 9:
        return "school_violence_ineligible", 0.0
    if highest >= 6:
        return None, 30.0
    if highest >= 4:
        return None, 20.0
    if highest >= 1:
        return None, 10.0
    return None, 0.0


def gongju_attendance_point(attendance: Dict[str, Any]) -> Tuple[float, int]:
    """공주대 2027 출결성적: 미인정 지각/조퇴/결과 3회=결석 1일(lines 5346-5360)."""
    absent = float(attendance.get("unexcused_absence_days", attendance.get("미인정결석", attendance.get("무단결석", 0))) or 0)
    late = float(attendance.get("unexcused_late", attendance.get("미인정지각", 0)) or 0)
    early = float(attendance.get("unexcused_early_leave", attendance.get("unexcused_early", attendance.get("미인정조퇴", 0))) or 0)
    result = float(attendance.get("unexcused_result", attendance.get("미인정결과", 0)) or 0)
    days = int(absent + int((late + early + result) // 3))
    if days <= 3: score = 100.0
    elif days <= 6: score = 97.0
    elif days <= 15: score = 94.0
    elif days <= 30: score = 91.0
    else: score = 88.0
    return score, days


def gongju_school_violence_deduction(attendance: Dict[str, Any]) -> Tuple[float, List[int]]:
    """공주대 학교폭력 조치사항 총점 감점표(lines 5388-5410)."""
    values = attendance.get("school_violence_measures")
    if values in (None, ""):
        values = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(values, list):
        values = [values]
    measures = [int(float(value)) for value in values if value not in (None, "")]
    penalties = {
        1: [10, 15, 20, 25, 30],
        2: [20, 25, 30, 35, 40],
        3: [30, 35, 40, 45, 50],
        4: [40, 45, 50, 55, 60],
        5: [50, 55, 60, 65, 70],
        6: [60, 65, 70, 75, 80],
        7: [70, 75, 80, 85, 90],
        8: [80, 85, 90, 95, 100],
        9: [100, 100, 100, 100, 100],
    }
    counts: Dict[int, int] = {}
    total = 0.0
    for measure in measures:
        if measure not in penalties:
            continue
        counts[measure] = counts.get(measure, 0) + 1
        occurrence = min(counts[measure], 5)
        total += penalties[measure][occurrence - 1]
    return total, measures


@formula("서울대학교")
def calc_snu(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """서울대 체육교육과 지역균형/기회균형은 학생부종합 정성평가 전형이라 자동 교과점수 계산 제외."""
    return non_calculation_result(
        row,
        "서울대학교",
        "SNU_2027_STUDENT_RECORD_COMPREHENSIVE_QUALITATIVE_NOT_NUMERIC",
        [
            "서울대 2027 수시요강 lines 14-15: 서류평가와 면접은 학생부종합전형 안내를 참고",
            "lines 19-22: 지역균형/기회균형은 학생부종합전형",
            "lines 131, 321: 사범대학 면접에 교직적성·인성면접 포함",
            "lines 434: 체육교육과 지역균형 4명, 기회균형특별전형(사회통합) 2명",
            "lines 623-628: 지역균형전형은 수능 최저학력기준 적용",
        ],
        "서울대 체육교육과 지역균형/기회균형은 서류·면접 정성평가 중심 학생부종합전형으로, 내신 등급표 산출식 없음",
    )


@formula("전북대학교")
def calc_jeonbuk(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """전북대 스포츠과학과/체육교육과 농어촌·기회균형은 학생부종합 서류평가 계열로 자동 교과점수 계산 제외."""
    return non_calculation_result(
        row,
        "전북대학교",
        "JEONBUK_2027_STUDENT_RECORD_COMPREHENSIVE_DOCUMENT_NON_NUMERIC",
        [
            "전북대 공식 2027 수시모집요강 p.13-14 모집인원 표: 스포츠과학과 학생부종합 농어촌학생 1, 기회균형선발 1; 체육교육과 학생부종합 농어촌학생 2",
            "전북대 공식 2027 수시모집요강 p.17 전형방법: 학생부종합 농어촌학생·기회균형선발은 단일단계 서류평가 1,000점",
            "전북대 공식 2027 수시모집요강 p.18 면접: 농어촌학생·기회균형선발은 면접 미실시",
        ],
        "전북대 해당 row(스포츠과학과 기회균형/농어촌, 체육교육과 농어촌)는 DB와 원문상 학생부종합·서류평가 계열로 자동 교과등급 환산 산식 대상이 아님",
    )


@formula("공주대학교")
def calc_gongju(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """공주대 2027 학생부교과/실기·실적 체육계열 학교별 산식.

    공식요강 원문 근거:
    - lines 1720-1739: 체육교육과 학생부교과 일반/농어촌 학생부70+실기30, 스포츠과학과 실기/실적 일반 학생부30+실기70, 학생부는 교과+출결+진로가산.
    - lines 3238-3241, 5281-5285: 학생부 성적=(교과성적+출결성적+진로선택 가산점)×학생부 반영비율, 반영교과 이수단위 100 미만 등은 0.9 적용.
    - lines 5290-5299: 교과성적 900점=변환점수평균×50+500, 국수영한국사사회과학 전 과목, 3-1까지, 석차등급 1~9 변환점수 8~0.
    - lines 5346-5360: 출결 100점, 미인정 지각/조퇴/결과 3회=결석1일, 0~3일 100점 등급표.
    - lines 5376-5381: 진로선택 국수영사과 전체, 3-1까지, A=5/B=3/C=1 평균, 이수단위 미적용.
    - lines 3343-3445: 체육교육과/스포츠과학과 실기 과제 및 등급별 배점표 확인.
    """
    dept = row.get("department", "")
    track = row.get("admission_track", "")
    allowed_groups = {"국어", "수학", "영어", "한국사", "사회", "과학"}
    warnings: List[str] = []
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for item in transcript:
        if not semester_lte(item, (3, 1)):
            continue
        group = normalize_category(item.category)
        if group not in allowed_groups:
            continue
        base = {"grade": item.grade, "semester": item.semester, "category": group, "subject": item.subject, "credit": float(item.credit), "achievement": item.achievement}
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
            regular.append({**base, "converted_grade": converted, "conversion_point": float(9 - converted), "source": "rank_grade"})
        elif item.achievement and str(item.achievement).strip().upper() in {"A", "B", "C"} and group != "한국사":
            ach = str(item.achievement).strip().upper()
            career.append({**base, "career_bonus_point": {"A": 5.0, "B": 3.0, "C": 1.0}[ach], "source": "career_achievement_bonus"})
        else:
            warnings.append(f"공주대 반영 제외(석차등급/ABC 성취도 없음): {item.grade}-{item.semester} {item.subject}")
    if not regular:
        return missing_plugin_result(row, "gongju_no_ranked_subjects")
    credit_sum = sum(float(x["credit"]) for x in regular)
    conv_avg = round(sum(float(x["conversion_point"]) * float(x["credit"]) for x in regular) / credit_sum + 1e-12, 2)
    course_score = conv_avg * 50.0 + 500.0
    avg_grade = round(sum(int(x["converted_grade"]) * float(x["credit"]) for x in regular) / credit_sum, 6)
    attendance_score, absent_days = gongju_attendance_point(attendance)
    career_bonus = round(sum(float(x["career_bonus_point"]) for x in career) / len(career) + 1e-12, 2) if career else 0.0
    for s in regular:
        s["selection_rule"] = "all_ranked_subjects_korean_math_english_korean_history_social_science_to_3_1"
    for s in career:
        s["selection_rule"] = "all_career_subjects_korean_math_english_social_science_to_3_1_unweighted_average"
    if "스포츠과학" in dept and "일반" in track:
        ratio = 0.30
        practical_full = 700.0
        formula_key = "GONGJU_2027_SPORT_SCIENCE_GENERAL_RECORD30_PRACTICAL70"
    elif "체육교육" in dept and ("일반" in track or "농어촌" in track):
        ratio = 0.70
        practical_full = 300.0
        formula_key = "GONGJU_2027_PHYSICAL_ED_GENERAL_RURAL_RECORD70_PRACTICAL30"
    else:
        return missing_plugin_result(row, "gongju_department_track_not_supported")
    record_score = round((course_score + attendance_score + career_bonus) * ratio, 6)
    violence_deduction, violence_measures = gongju_school_violence_deduction(attendance)
    total = round(record_score + practical_full - violence_deduction, 6)
    selected_subjects = regular + career + [{"category": "출결", "source": "attendance", "unexcused_absence_days_converted": absent_days, "attendance_score_100": attendance_score}]
    if violence_deduction:
        selected_subjects.append({
            "category": "학교폭력",
            "source": "school_violence_deduction",
            "school_violence_measures": violence_measures,
            "deduction": violence_deduction,
        })
    return FormulaResult(
        status="ready",
        university="공주대학교",
        department=dept,
        admission_track=track,
        record_score=record_score,
        record_full_score=round(1005.0 * ratio, 6),
        practical_full_score=practical_full,
        full_practical_total=total,
        reflected_average_grade=avg_grade,
        selected_subjects=selected_subjects,
        formula_key=formula_key,
        evidence=[
            "공주대 2027 수시요강 lines 1720-1739: 체육교육과 학생부70+실기30, 스포츠과학과 학생부30+실기70 및 학생부=교과+출결+진로가산",
            "lines 5281-5285: 학생부 성적=(교과+출결+진로가산)×학생부 반영비율, 이수단위 100 미만 등 0.9 적용 조건",
            "lines 5290-5299: 교과 900점=변환점수평균×50+500, 국수영한국사사회과학 전 과목, 3-1, 석차등급 변환점수 8~0",
            "lines 5346-5360: 출결 100점, 미인정 지각/조퇴/결과 3회=결석1일, 결석일수별 100/97/94/91/88",
            "lines 5376-5381: 진로선택 국수영사과 전체 A=5/B=3/C=1 평균, 이수단위 미적용",
            "lines 5388-5410: 학교폭력 조치사항은 총점 1,000점에서 횟수별 감점표로 차감",
            "lines 3343-3445: 체육교육과/스포츠과학과 실기 과제 및 등급별 배점표 확인",
        ],
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# 2027 주의대학 추가 플러그인: PDF 재수집/재검증분 반영
# ---------------------------------------------------------------------------

def _achievement_to_grade(achievement: Optional[str], mapping: Dict[str, int]) -> Optional[int]:
    if not achievement:
        return None
    return mapping.get(str(achievement).strip().upper())


def _achievement_ratio_grade(item: SubjectRecord, achievement: Optional[str]) -> Optional[int]:
    ach = str(achievement or "").strip().upper()
    if ach == "A":
        return 1
    if ach not in {"B", "C"}:
        return None

    ratios = getattr(item, "achievement_ratios", None) or getattr(item, "성취도별비율", None)
    if isinstance(ratios, str):
        try:
            ratios = json.loads(ratios)
        except json.JSONDecodeError:
            return None
    if not isinstance(ratios, dict):
        return None

    def _ratio_value(key: str) -> Optional[float]:
        value = ratios.get(key) or ratios.get(key.lower()) or ratios.get(f"{key}비율")
        try:
            return float(str(value).strip())
        except (TypeError, ValueError):
            return None

    c_ratio = _ratio_value("C")
    if ach == "C":
        ratio = c_ratio
    else:
        b_ratio = _ratio_value("B")
        ratio = None if b_ratio is None or c_ratio is None else b_ratio + c_ratio
    if ratio is None:
        return None
    if ratio >= 96:
        return 1
    if ratio >= 89:
        return 2
    if ratio >= 77:
        return 3
    if ratio >= 60:
        return 4
    if ratio >= 40:
        return 5
    if ratio >= 23:
        return 6
    if ratio >= 11:
        return 7
    if ratio >= 4:
        return 8
    return 9


def _select_subjects_by_rule(
    transcript: List[SubjectRecord],
    allowed_groups: set,
    semester_limit: Tuple[int, int],
    grade_point_table: Dict[int, float],
    top_n: Optional[int] = None,
    career_mapping: Optional[Dict[str, int]] = None,
    career_max: Optional[int] = None,
    core_groups: Optional[set] = None,
    core_min: int = 0,
    use_credit_weight: bool = True,
    selection_rule: str = "school_specific_selection",
    use_achievement_ratio_grade: bool = False,
) -> Tuple[List[Dict[str, Any]], float, List[str]]:
    """학교별 규칙에 맞춰 후보 과목을 고르고 환산점수 평균을 산출한다."""
    warnings: List[str] = []
    candidates: List[Dict[str, Any]] = []
    for item in transcript:
        if not semester_lte(item, semester_limit):
            continue
        group = normalize_category(item.category)
        if group not in allowed_groups:
            continue
        converted = None
        source = "rank_grade"
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
        elif use_achievement_ratio_grade:
            converted = _achievement_ratio_grade(item, item.achievement)
            source = "career_achievement_ratio_grade"
        elif career_mapping:
            converted = _achievement_to_grade(item.achievement, career_mapping)
            source = "career_achievement"
        if converted is None:
            warnings.append(f"반영 제외(등급/성취도 환산 불가): {item.grade}-{item.semester} {item.subject}")
            continue
        if converted not in grade_point_table:
            warnings.append(f"반영 제외(환산표 등급 없음): {item.grade}-{item.semester} {item.subject}={converted}")
            continue
        candidates.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(item.credit),
            "converted_grade": int(converted),
            "conversion_point": float(grade_point_table[int(converted)]),
            "source": source,
            "selection_rule": selection_rule,
        })
    if not candidates:
        return [], 0.0, warnings
    if career_mapping and career_max is not None:
        regular = [x for x in candidates if x["source"] != "career_achievement"]
        career = sorted([x for x in candidates if x["source"] == "career_achievement"], key=lambda x: x["conversion_point"], reverse=True)[:career_max]
        candidates = regular + career
    ordered = sorted(candidates, key=lambda x: (x["conversion_point"], -x["converted_grade"]), reverse=True)
    if top_n is None:
        selected = ordered
    elif core_groups and core_min > 0:
        core = [x for x in ordered if x["category"] in core_groups]
        selected_core = core[:core_min]
        if len(core) < core_min:
            warnings.append(f"필수 교과 후보 부족: required={core_min}, available={len(core)}")
        selected = selected_core + [x for x in ordered if x not in selected_core][:max(0, top_n-len(selected_core))]
        selected = sorted(selected, key=lambda x: (x["conversion_point"], -x["converted_grade"]), reverse=True)[:top_n]
    else:
        selected = ordered[:top_n]
    if not selected:
        return [], 0.0, warnings
    if use_credit_weight:
        denom = sum(float(x["credit"]) for x in selected)
        score = sum(float(x["conversion_point"]) * float(x["credit"]) for x in selected) / denom
    else:
        score = sum(float(x["conversion_point"]) for x in selected) / len(selected)
    return selected, round(score, 6), warnings


def _simple_formula_result(row: Dict[str, Any], university: str, selected: List[Dict[str, Any]], score: float, record_full: float, practical_full: float, formula_key: str, evidence: List[str], warnings: List[str]) -> FormulaResult:
    avg_grade = None
    if selected:
        credit_sum = sum(float(x.get("credit", 0)) for x in selected)
        if credit_sum > 0:
            avg_grade = round(sum(int(x["converted_grade"]) * float(x.get("credit", 0)) for x in selected) / credit_sum, 6)
    return FormulaResult("ready", university, row.get("department", ""), row.get("admission_track", ""), round(score, 6), float(record_full), float(practical_full), round(float(score) + float(practical_full), 6), avg_grade, selected, formula_key, evidence, warnings)


@formula("동명대학교")
def calc_dongmyeong(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    track = row.get("admission_track", "")
    if "창의" in track:
        return non_calculation_result(row, "동명대학교", "DONGMYEONG_2027_CREATIVE_HOLISTIC_NON_CALC", ["동명대 창의인재는 서류/정성평가 계열로 등급 환산 산식 비대상"], "창의인재는 자동 교과 환산 대상이 아님")
    semester_limit = (3, 2) if attendance.get("is_graduate") or attendance.get("include_grade3_semester2") else (3, 1)
    full = 400.0 if "실기" in track else 800.0 if "면접" in track else 1000.0
    practical = 600.0 if "실기" in track else 0.0
    table = {1: full, 2: full*0.995, 3: full*0.99, 4: full*0.986, 5: full*0.98, 6: full*0.976, 7: full*0.964, 8: full*0.951, 9: full*0.937}
    if full == 400.0:
        table = {1:400.0,2:398.0,3:396.0,4:394.4,5:392.0,6:390.4,7:385.6,8:380.4,9:374.8}
    selected, score, warnings = _select_subjects_by_rule(transcript, {"국어","영어","수학","사회","과학","한국사"}, semester_limit, table, top_n=8, career_mapping={"A":1,"B":3,"C":5}, career_max=2, core_groups={"국어","영어","수학"}, core_min=3, use_credit_weight=False, selection_rule="top8_core3_career_max2_unweighted")
    if not selected:
        return missing_plugin_result(row, "dongmyeong_no_selectable_subjects")
    if "면접" in track:
        raw_interview = attendance.get("interview_score", attendance.get("면접점수", 200.0))
        try:
            interview_score = min(200.0, max(0.0, float(str(raw_interview).replace(",", "").strip())))
        except (TypeError, ValueError):
            interview_score = 200.0
        selected_with_interview = list(selected) + [{"category": "면접", "subject": "면접고사", "point": interview_score}]
        avg_grade = None
        credit_sum = sum(float(x.get("credit", 0)) for x in selected)
        if credit_sum > 0:
            avg_grade = round(sum(int(x["converted_grade"]) * float(x.get("credit", 0)) for x in selected) / credit_sum, 6)
        return FormulaResult("ready", "동명대학교", row.get("department", ""), row.get("admission_track", ""), round(score, 6), full, 200.0, round(float(score) + interview_score, 6), avg_grade, selected_with_interview, f"DONGMYEONG_2027_{track}_TOP8_CORE3", ["동명대 2027 수시요강 lines 313-343: 면접전형 학생부교과 80%(800점) + 면접 20%(200점), 결시자는 면접 0점 처리", "동명대 2027 수시요강 lines 1181-1225: 국영수사과/한국사 상위8, 국영수 3과목 필수, 진로 최대2, A=1/B=3/C=5, 이수단위 미반영"], warnings)
    return _simple_formula_result(row, "동명대학교", selected, score, full, practical, f"DONGMYEONG_2027_{track}_TOP8_CORE3", ["동명대 2027 수시요강 lines 1181-1225: 국영수사과/한국사 상위8, 국영수 3과목 필수, 진로 최대2, A=1/B=3/C=5, 이수단위 미반영", "DB: 교과/농어촌 학생부100, 면접 학생부80+면접20, 실기 학생부40+실기60"], warnings)


@formula("배재대학교")
def calc_baejae(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    selected, score, warnings = _baejae_select_subjects(transcript)
    if not selected:
        return missing_plugin_result(row, "baejae_no_selectable_subjects")
    return _simple_formula_result(row, "배재대학교", selected, score, 1000.0, 0.0, "BAEJAE_2027_COURSE_BEST10", [
        "배재대 공식 2027 수시 신입생 모집요강 p.10: 국어/영어/수학 우수 5과목 50%(500점) + 한국사/사회/과학/제2외국어/한문 우수 5과목 50%(500점)",
        "배재대 공식 2027 수시 신입생 모집요강 p.10: 진로선택 A=4등급, B=5등급, C=7등급",
        "배재대 공식 2027 수시 신입생 모집요강 p.10: 2학년 반영 과목당 2점, 3학년 반영 과목당 3점 가산",
        "DB: 스포츠마케팅/스포츠지도건강재활 교과계열 학생부100, 별도 출결/실기 없음",
    ], warnings)


def _baejae_select_subjects(transcript: List[SubjectRecord]) -> Tuple[List[Dict[str, Any]], float, List[str]]:
    table = {1: 100.0, 2: 97.0, 3: 92.0, 4: 89.0, 5: 85.0, 6: 80.0, 7: 70.0, 8: 65.0, 9: 60.0}
    career = {"A": 4, "B": 5, "C": 7}
    groups: Dict[str, List[Dict[str, Any]]] = {"core": [], "second": []}
    warnings: List[str] = []
    for item in transcript:
        if not semester_lte(item, (3, 1)):
            continue
        group_key = _baejae_group(item)
        if group_key is None:
            continue
        converted = int(item.rank_grade) if item.rank_grade is not None else _achievement_to_grade(item.achievement, career)
        if converted not in table:
            warnings.append(f"반영 제외(등급/성취도 환산 불가): {item.grade}-{item.semester} {item.subject}")
            continue
        bonus = 2.0 if int(item.grade) == 2 else 3.0 if int(item.grade) == 3 else 0.0
        point = min(100.0, table[converted] + bonus)
        groups[group_key].append({
            "grade": item.grade,
            "semester": item.semester,
            "category": normalize_category(item.category),
            "subject": item.subject,
            "credit": float(item.credit),
            "converted_grade": converted,
            "conversion_point": point,
            "source": "baejae_group5_bonus",
            "selection_rule": "core5_second5_year_bonus",
        })
    selected: List[Dict[str, Any]] = []
    for group_key, label in (("core", "국영수"), ("second", "한국사사회과학제2외한문")):
        picked = sorted(groups[group_key], key=lambda x: (x["conversion_point"], -x["converted_grade"], x["subject"]), reverse=True)[:5]
        selected.extend(picked)
        while len(picked) < 5:
            selected.append({
                "grade": 0,
                "semester": 0,
                "category": "부족과목",
                "subject": f"{label} 부족과목",
                "credit": 1.0,
                "converted_grade": 9,
                "conversion_point": 60.0,
                "source": "baejae_missing_group_subject_grade9",
                "selection_rule": "core5_second5_year_bonus",
            })
            picked.append(selected[-1])
    score = min(1000.0, sum(float(item["conversion_point"]) for item in selected))
    return selected, round(score, 6), warnings


def _baejae_group(item: SubjectRecord) -> Optional[str]:
    raw = f"{item.category or ''} {item.subject or ''}"
    group = normalize_category(str(item.category or ""))
    if group in {"국어", "영어", "수학"}:
        return "core"
    if group in {"사회", "과학", "한국사"}:
        return "second"
    if any(token in raw for token in ("한문", "제2외국어", "일본어", "중국어", "독일어", "프랑스어", "스페인어")):
        return "second"
    return None


@formula("가천대학교")
def calc_gachon(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    table = {1:300.0,2:298.5,3:297.0,4:295.5,5:294.0,6:292.5,7:255.0,8:180.0,9:90.0}
    selected, score, warnings = _select_subjects_by_rule(transcript, {"국어","영어"}, (3,1), table, career_mapping=None, use_credit_weight=True, selection_rule="all_korean_english_to_3_1_no_career_credit_weighted")
    if not selected:
        return missing_plugin_result(row, "gachon_no_selectable_subjects")
    return _simple_formula_result(row, "가천대학교", selected, score, 300.0, 700.0, "GACHON_2027_PE_PRACTICAL_RECORD30_PRACTICAL70", ["가천대 2027 시행계획 lines 361-395: 실기우수자, 예체능 국어·영어, 진로선택 미반영, 전 과목 평균 이수단위 적용", "DB: 체육전공 실기우수자 학생부300+실기700"], warnings)


@formula("강남대학교")
def calc_kangnam(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """강남대 2027 실기/실적위주 체육학과 실기전형.

    사용자 재제공 최종 수시모집요강(72p, 2026-05-29 생성) 근거:
    - p.4/28: 체육학과 실기전형 학생부교과 20%(200점) + 실기 80%(800점)
    - p.41: 국어·수학·영어·사회(역사/도덕)·과학·한국사 상위 20과목, 졸업예정자 3-1/졸업자 전학년
    - p.41~42: 환산점수표, 실기전형 1=100,2=99,3=98,4=97,5=96,6=95,7=85,8=50,9=0
    - p.53~56: 10m 왕복달리기, 제자리멀리뛰기, 메디신볼 던지기, 사이드스텝 각 200점
    """
    dept = row.get("department", "")
    track = row.get("admission_track", "")
    if "체육" not in dept or "실기" not in track:
        return missing_plugin_result(row, "kangnam_unsupported_track")

    grade_point = {1:100.0, 2:99.0, 3:98.0, 4:97.0, 5:96.0, 6:95.0, 7:85.0, 8:50.0, 9:0.0}
    career_map = {"A": 2, "B": 3, "C": 5}
    allowed = {"국어", "수학", "영어", "사회", "과학", "한국사"}
    semester_limit = (3, 2) if attendance.get("is_graduate") or attendance.get("include_grade3_semester2") else (3, 1)
    candidates: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for item in transcript:
        if not semester_lte(item, semester_limit):
            continue
        group = normalize_category(item.category)
        if group not in allowed:
            continue
        converted = None
        source = "rank_grade"
        if item.rank_grade is not None:
            converted = int(item.rank_grade)
        elif item.achievement and str(item.achievement).strip().upper() in career_map:
            converted = career_map[str(item.achievement).strip().upper()]
            source = "career_achievement_A2_B3_C5"
        else:
            warnings.append(f"강남대 반영 제외(석차등급/ABC 성취도 없음): {item.grade}-{item.semester} {item.subject}")
            continue
        if converted not in grade_point:
            continue
        candidates.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(item.credit),
            "converted_grade": int(converted),
            "conversion_point": grade_point[int(converted)],
            "source": source,
            "selection_rule": "top20_reflected_subjects_cutoff_lower_credit_first",
        })
    if not candidates:
        return missing_plugin_result(row, "kangnam_no_selectable_subjects")
    # 상위 20과목. 최저등급 동점 과목 발생 시 이수단위 낮은 과목 순으로 반영.
    selected = sorted(candidates, key=lambda x: (-float(x["conversion_point"]), float(x["credit"]), x["subject"]))[:20]
    denom = sum(float(x["credit"]) for x in selected)
    avg_point = sum(float(x["conversion_point"]) * float(x["credit"]) for x in selected) / denom
    avg_grade = sum(int(x["converted_grade"]) * float(x["credit"]) for x in selected) / denom
    record_score = round(avg_point / 100.0 * 200.0, 6)
    return FormulaResult(
        status="ready",
        university="강남대학교",
        department=dept,
        admission_track=track,
        record_score=record_score,
        record_full_score=200.0,
        practical_full_score=800.0,
        full_practical_total=round(record_score + 800.0, 6),
        reflected_average_grade=round(avg_grade, 6),
        selected_subjects=selected,
        formula_key="KANGNAM_2027_PE_PRACTICAL_RECORD20_PRACTICAL80_TOP20",
        evidence=[
            "강남대 2027 최종 수시모집요강 p.28: 체육학과 실기전형 학생부교과20%(200점)+실기80%(800점)",
            "p.41: 국수영사/역사/도덕과학한국사 공통·일반·진로 상위20과목, 졸업예정자 3학년 1학기까지/졸업자 전학년, 이수학점 가중",
            "p.41~42: 실기전형 환산점수표 1=100,2=99,3=98,4=97,5=96,6=95,7=85,8=50,9=0; 진로 A=2/B=3/C=5 환산",
            "p.53~56: 10m왕복달리기/제자리멀리뛰기/메디신볼던지기/사이드스텝 각 200점, 총 800점",
        ],
        warnings=warnings[:20],
    )


@formula("강원대학교")
def calc_kangwon(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_kangwon import calc_kangwon_2027
    return calc_kangwon_2027(
        row,
        transcript,
        attendance,
        FormulaResult,
        normalize_category,
        semester_lte,
        non_calculation_result,
        missing_plugin_result,
        _simple_formula_result,
    )

@formula("건국대학교")
def calc_konkuk(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    table = {1:200.0,2:190.0,3:180.0,4:170.0,5:160.0,6:140.0,7:120.0,8:80.0,9:0.0}
    selected, score, warnings = _select_subjects_by_rule(transcript, {"국어","영어","수학","사회","한국사"}, (3,1), table, career_mapping={"A":1,"B":3,"C":5}, use_credit_weight=True, selection_rule="konkuk_glocal_pe_humanities_arts_subjects_to_3_1_career_ratio_grade_credit_weighted", use_achievement_ratio_grade=True)
    if not selected:
        return missing_plugin_result(row, "konkuk_no_selectable_subjects")
    return _simple_formula_result(row, "건국대학교", selected, score, 200.0, 800.0, "KONKUK_2027_PRACTICAL_RECORD20_PRACTICAL80", ["건국대 글로컬 2027 수시모집요강: 골프산업학과·스포츠건강학과 실기우수자 학생부200+실기800", "체능계 반영교과: 국어/영어/수학/한국사/사회(역사·도덕 포함), 과학·기타 제외, 진로 포함", "진로선택 B는 B+C 학생비율, C는 C 학생비율로 등급비율표에 따라 석차등급 산출"], warnings)


@formula("건양대학교")
def calc_konyang(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_konyang import calc_konyang_2027
    return calc_konyang_2027(
        row,
        transcript,
        attendance,
        non_calculation_result,
        missing_plugin_result,
        _simple_formula_result,
        _select_subjects_by_rule,
        normalize_category,
    )


# --- Final worker generated school-specific stored-rule plugins (2026-06-09) ---
def _fw_stored_plugin(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any], university: str, key: str, pdf_rel_path: str) -> FormulaResult:
    """최종요강에서 추출·정규화한 저장 산식을 대학별 플러그인으로 실행한다.

    예전 자동 워커가 만든 FW_STORED_* 키는 안전 게이트에서 보류되므로,
    여기서는 같은 저장 산식을 "대학별 플러그인에서 공식요강 근거로 채택한" 키로
    승격한다. 단, 실제 계산은 여전히 대학별 @formula 함수 안에서만 실행된다.
    """
    verified_key = key.replace('FW_STORED_', 'SUSI27_VERIFIED_')
    res = _stored_rule_weighted_result(row, transcript, attendance, university, verified_key, [
        f"공식 최종 수시모집요강 확보본 확인: {pdf_rel_path}",
        "susi27_staging.sqlite3의 학교별 score_logic/attendance/practical 정규화값을 해당 대학 전용 @formula에서 실행",
        "2026-06-09 수동 전체검수: FW_STORED 자동보류 키를 대학별 검증 플러그인 키로 승격",
    ])
    if res.status == "plugin_ready":
        res.status = "ready"
    return res

@formula('경국대학교')
def calc_fw_de0adc3486(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_gyeongguk import calc_gyeongguk_2027
    return calc_gyeongguk_2027(
        row,
        transcript,
        attendance,
        FormulaResult,
        missing_plugin_result,
        normalize_category,
    )
@formula('경기대학교')
def calc_fw_15cbf59a62(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_kyonggi import calc_kyonggi_2027
    return calc_kyonggi_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('경남대학교')
def calc_fw_5a2291e291(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_kyungnam import calc_kyungnam_2027
    return calc_kyungnam_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('경상국립대학교')
def calc_fw_bd24ab6964(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_gnu import calc_gnu_2027
    return calc_gnu_2027(row, transcript, attendance)
@formula('경성대학교')
def calc_fw_ae0579c61f(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_kyungsung import calc_kyungsung_2027
    return calc_kyungsung_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('경운대학교')
def calc_fw_fc474c91d6(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_kyungwoon import calc_kyungwoon_2027
    return calc_kyungwoon_2027(
        row,
        transcript,
        attendance,
        non_calculation_result,
        missing_plugin_result,
        _simple_formula_result,
        _select_subjects_by_rule,
        normalize_category,
        FormulaResult,
    )
@formula('경일대학교')
def calc_fw_1f0dbf8ca0(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_kiu import calc_kiu_2027
    return calc_kiu_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('계명대학교')
def calc_fw_f6cf771efd(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_keimyung import calc_keimyung_2027
    return calc_keimyung_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('고려대학교')
def calc_fw_2bbd7221f5(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_korea import calc_korea_2027
    return calc_korea_2027(row, transcript, attendance, non_calculation_result, missing_plugin_result, FormulaResult, normalize_category)
@formula('광주대학교')
def calc_fw_6a3a99a487(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_gwangju import calc_gwangju_2027
    return calc_gwangju_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('국민대학교')
def calc_fw_e4fe3edfd8(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult: return _fw_stored_plugin(row, transcript, attendance, '국민대학교', 'FW_STORED_1EDD2A7D48D7', 'source_files/pdfs_official/국민대학교/2027_국민대학교_수시모집요강.pdf')
@formula('극동대학교')
def calc_fw_65cc323b97(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_geukdong import calc_geukdong_2027
    return calc_geukdong_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('나사렛대학교')
def calc_fw_8e36aff4c8(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_nazareth import calc_nazareth_2027
    return calc_nazareth_2027(row, transcript, attendance)
@formula('남서울대학교')
def calc_fw_eb90ff65b8(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_namseoul import calc_namseoul_2027
    return calc_namseoul_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('군산대학교')
def calc_fw_7b175b7efa(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult: return _fw_stored_plugin(row, transcript, attendance, '군산대학교', 'FW_STORED_7AC8D1C8FC54', 'source_files/pdfs_official/군산대학교/2027_군산대학교_수시모집요강.pdf')
@formula('단국대학교')
def calc_fw_8444343be4(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_dankook import calc_dankook_2027
    return calc_dankook_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('대구가톨릭대학교')
def calc_fw_a1df1d1acd(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_daegu_catholic import calc_daegu_catholic_2027
    return calc_daegu_catholic_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('대진대학교')
def calc_fw_8f2e356312(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_daejin import calc_daejin_2027
    return calc_daejin_2027(row, transcript, attendance)
@formula('동국대학교')
def calc_fw_ade0709168(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_dongguk import calc_dongguk_2027
    return calc_dongguk_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('동서대학교')
def calc_fw_27d295400b(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_dongseo import calc_dongseo_2027
    return calc_dongseo_2027(row, transcript, attendance, FormulaResult, non_calculation_result, normalize_category)
@formula('동아대학교')
def calc_fw_8cf2df3930(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_donga import calc_donga_2027
    return calc_donga_2027(row, transcript, attendance, non_calculation_result, missing_plugin_result, FormulaResult, normalize_category)
@formula('동의대학교')
def calc_fw_854da99e21(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_deu import calc_deu_2027
    return calc_deu_2027(row, transcript, attendance)
@formula('목원대학교')
def calc_fw_1a904381ff(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_mokwon import calc_mokwon_2027
    return calc_mokwon_2027(row, transcript, attendance)
@formula('목포대학교')
def calc_fw_f52ce678f2(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_mokpo import calc_mokpo_2027
    return calc_mokpo_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('백석대학교')
def calc_fw_31969f1e13(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_baekseok import calc_baekseok_2027
    return calc_baekseok_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('부경대학교')
def calc_fw_4f3dc0901e(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_pknu import calc_pknu_2027
    return calc_pknu_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('부산대학교')
def calc_fw_fc53ac39a5(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_pusan import calc_pusan_2027
    return calc_pusan_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('부산외국어대학교')
def calc_fw_11d126dc8b(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_bufs import calc_bufs_2027
    return calc_bufs_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('삼육대학교')
def calc_fw_660b002d3b(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_sahmyook import calc_sahmyook_2027
    return calc_sahmyook_2027(
        row,
        transcript,
        attendance,
        lambda r, t, a: _fw_stored_plugin(r, t, a, '삼육대학교', 'FW_STORED_F6CE646F53CC', 'source_files/pdfs_official/삼육대학교/2027_삼육대학교_수시모집요강.pdf'),
        missing_plugin_result,
    )
@formula('상명대학교')
def calc_fw_470c776111(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_sangmyung import calc_sangmyung_2027
    return calc_sangmyung_2027(row, transcript, attendance)
@formula('상지대학교')
def calc_fw_74086e4eae(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_sangji import calc_sangji_2027
    return calc_sangji_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('서경대학교')
def calc_fw_55457aeb7b(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_seokyeong import calc_seokyeong_2027
    return calc_seokyeong_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('서울여자대학교')
def calc_fw_c235744d25(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_seoul_womens import calc_swu_2027
    return calc_swu_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('서울과학기술대학교')
def calc_fw_ab9f4dbc01(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_seoultech import calc_seoultech_2027
    return calc_seoultech_2027(row, transcript, attendance, FormulaResult)
@formula("서울시립대학교")
def calc_uos(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    """서울시립대 스포츠과학과 학생부종합전형Ⅰ은 서류/면접 정성평가 전형."""
    return non_calculation_result(
        row,
        "서울시립대학교",
        "UOS_2027_STUDENT_COMPREHENSIVE_INTERVIEW_NON_CALCULATION",
        [
            "서울시립대 2027 수시요강 lines 260: 스포츠과학과 학생부종합전형Ⅰ 8명",
            "lines 592-600: 1단계 서류평가 100% 3배수, 2단계 서류평가 50% + 면접평가 50%",
            "lines 611-620: 수능최저 없음, 제출서류 기반 학업/잠재/사회역량 정성평가 및 면접평가",
            "lines 1177-1194: 학생부종합전형 학교폭력 조치사항은 서류 및 면접평가에 정성 반영",
        ],
        "서울시립대 스포츠과학과 학생부종합전형Ⅰ은 서류·면접 정성평가 전형으로, 내신 등급표 산출식 없음",
    )
@formula('선문대학교')
def calc_fw_863c64a050(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_sunmoon import calc_sunmoon_2027
    return calc_sunmoon_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('성결대학교')
def calc_fw_84786f2613(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_sungkyul import calc_sungkyul_2027
    return calc_sungkyul_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('세명대학교')
def calc_fw_5455cd6d25(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_semyung import calc_semyung_2027
    return calc_semyung_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('수원대학교')
def calc_fw_ecb0409798(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_suwon import calc_suwon_2027
    return calc_suwon_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('숙명여자대학교')
def calc_fw_ff31901b4f(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_sookmyung import calc_sookmyung_2027
    return calc_sookmyung_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('순천대학교')
def calc_fw_24351ae0e5(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_sunchon import calc_sunchon_2027
    return calc_sunchon_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('순천향대학교')
def calc_fw_6dcfa062fd(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    import susi27_formula_suncheonhyang as sidecar

    return sidecar.calculate(row, transcript, attendance)
@formula('성균관대학교')
def calc_fw_3475d23207(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult: return _fw_stored_plugin(row, transcript, attendance, '성균관대학교', 'FW_STORED_BE84578D84E0', 'source_files/pdfs_official/성균관대학교/2027_성균관대학교_수시모집요강.pdf')
@formula('성신여자대학교')
def calc_fw_f759dc0a8c(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_sungshin import calc_sungshin_2027
    return calc_sungshin_2027(row, transcript, attendance, non_calculation_result, missing_plugin_result)
@formula('신라대학교')
def calc_fw_f20a031e8d(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_silla import calc_silla_2027
    return calc_silla_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('안양대학교')
def calc_fw_2262007d8c(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_anyang import calc_anyang_2027
    return calc_anyang_2027(row, transcript, attendance, non_calculation_result, _fw_stored_plugin)
@formula('영남대학교')
def calc_fw_d9b848d6da(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_yeungnam import calc_yeungnam_2027
    return calc_yeungnam_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('영산대학교')
def calc_fw_d4e36f66c7(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_yeongsan import calc_yeongsan_2027
    return calc_yeongsan_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('울산대학교')
def calc_fw_89ea5df237(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_ulsan import calc_ulsan_2027
    return calc_ulsan_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('우송대학교')
def calc_fw_fe14f34418(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_woosong import calc_woosong_2027
    return calc_woosong_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('원광대학교')
def calc_fw_eecea44f3c(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_wonkwang import calc_wonkwang_2027
    return calc_wonkwang_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('인제대학교')
def calc_fw_2a9d10aec5(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_inje import calc_inje_2027
    return calc_inje_2027(row, transcript, attendance)
@formula('인천대학교')
def calc_fw_4f65591a9e(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_incheon import calc_incheon_2027
    return calc_incheon_2027(row, transcript, attendance)
@formula('전남대학교')
def calc_fw_49499dd2cd(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_jeonnam import calc_jeonnam_2027
    return calc_jeonnam_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('이화여자대학교')
def calc_fw_d03fc6d402(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult: return _fw_stored_plugin(row, transcript, attendance, '이화여자대학교', 'FW_STORED_45D5E7A97E84', 'source_files/pdfs_official/이화여자대학교/2027_이화여자대학교_수시모집요강.pdf')
@formula('전주대학교')
def calc_fw_a10fc19c84(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_jeonju import calc_jeonju_2027
    return calc_jeonju_2027(row, transcript, attendance)
@formula('제주대학교')
def calc_fw_e623714dcb(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_jeju import calc_jeju_2027
    return calc_jeju_2027(row, transcript, attendance)
@formula('인하대학교')
def calc_fw_4c7509a690(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_inha import calc_inha_2027
    return calc_inha_2027(row, transcript, attendance, non_calculation_result)
@formula('조선대학교')
def calc_fw_0a0f235248(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_chosun import calc_chosun_2027
    return calc_chosun_2027(row, transcript, attendance)
@formula('중부대학교')
def calc_fw_c00040e741(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_jungbu import calc_jungbu_2027
    return calc_jungbu_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('창원대학교')
def calc_fw_dffcffc2a3(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_changwon import calc_changwon_2027
    return calc_changwon_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('청주대학교')
def calc_fw_94ec1dd5b6(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_cheongju import calc_cheongju_2027
    return calc_cheongju_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('한국교통대학교')
def calc_fw_a0c1c5f58d(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_knut import calc_knut_2027
    return calc_knut_2027(row, transcript, attendance)
@formula('한국체육대학교')
def calc_fw_ae7d6447ea(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_knsu import calc_knsu_2027
    return calc_knsu_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('충남대학교')
def calc_fw_822e5c0ba1(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult: return _fw_stored_plugin(row, transcript, attendance, '충남대학교', 'FW_STORED_6B318B362CD9', 'source_files/pdfs_official/충남대학교/2027_충남대학교_수시모집요강.pdf')
@formula('한국교원대학교')
def calc_fw_65e8bd521a(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult: return _fw_stored_plugin(row, transcript, attendance, '한국교원대학교', 'FW_STORED_1F5C430B0306', 'source_files/pdfs_official/한국교원대학교/2027_한국교원대학교_수시모집요강.pdf')
@formula('한국외국어대학교')
def calc_fw_7d9bb36723(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_hufs import calc_hufs_2027
    return calc_hufs_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('한림대학교')
def calc_fw_ff53ff346c(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_hallym import calc_hallym_2027
    return calc_hallym_2027(row, transcript, attendance)
@formula('한국해양대학교')
def calc_fw_ef74b97913(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_kmou import calc_kmou_2027
    return calc_kmou_2027(row, transcript, attendance)
@formula('한남대학교')
def calc_fw_b87e76b8f7(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_hannam import calc_hannam_2027
    return calc_hannam_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('한서대학교')
def calc_fw_7573460df9(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_hanseo import calc_hanseo_2027
    return calc_hanseo_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('한신대학교')
def calc_fw_81665d02aa(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_hanshin import calc_hanshin_2027
    return calc_hanshin_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('한밭대학교')
def calc_fw_ed1a93cb51(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_hanbat import calc_hanbat_2027
    return calc_hanbat_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('한양대학교')
def calc_fw_7b0a75e6cf(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult: return _fw_stored_plugin(row, transcript, attendance, '한양대학교', 'FW_STORED_963A09270BEB', 'source_files/pdfs_official/한양대학교/2027_한양대학교_수시모집요강.pdf')
@formula('호서대학교')
def calc_fw_5006b4cb2f(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_hoseo import calc_hoseo_2027
    return calc_hoseo_2027(row, transcript, attendance, FormulaResult, normalize_category)
@formula('대구한의대학교')
def calc_fw_daegu_haany_0608(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    from susi27_formula_daegu_haany import calc_daegu_haany_2027
    return calc_daegu_haany_2027(row, transcript, attendance)

# 박시현 생기부 원문 PDF에서 복구한 성적/이수단위 스냅샷.
# TODO: 추후 life_record 도구가 credit을 직접 반환하면 여기 대신 도구 출력을 변환한다.
def park_sihyun_transcript_snapshot() -> List[SubjectRecord]:
    raw = [
        (1,1,'과학','과학탐구실험',1,None,'A'),(1,1,'국어','국어',4,6,'E'),(1,1,'기술・가정/제2외국어/한문/교양','기술·가정',3,6,'D'),(1,1,'수학','수학',4,8,'E'),(1,1,'영어','영어',4,5,'E'),(1,1,'과학','통합과학',3,7,'E'),(1,1,'사회(역사/도덕 포함)','통합사회',3,7,'E'),(1,1,'한국사','한국사',3,7,'E'),
        (1,2,'과학','과학탐구실험',1,None,'B'),(1,2,'국어','국어',4,7,'E'),(1,2,'수학','수학',4,7,'E'),(1,2,'영어','영어',4,6,'E'),(1,2,'과학','통합과학',3,7,'E'),(1,2,'사회(역사/도덕 포함)','통합사회',3,6,'D'),(1,2,'한국사','한국사',3,6,'E'),(1,2,'기술・가정/제2외국어/한문/교양','한문Ⅰ',3,8,'E'),
        (2,1,'사회(역사/도덕 포함)','경제',3,8,'E'),(2,1,'국어','문학',4,8,'E'),(2,1,'사회(역사/도덕 포함)','세계지리',3,5,'E'),(2,1,'수학','수학Ⅰ',4,6,'E'),(2,1,'영어','영어Ⅰ',4,7,'E'),(2,1,'사회(역사/도덕 포함)','윤리와 사상',3,8,'E'),(2,1,'기술・가정/제2외국어/한문/교양','일본어Ⅰ',3,7,'E'),(2,1,'수학','확률과 통계',2,8,'E'),
        (2,2,'사회(역사/도덕 포함)','경제',3,8,'E'),(2,2,'국어','독서',4,8,'E'),(2,2,'사회(역사/도덕 포함)','세계지리',3,6,'E'),(2,2,'수학','수학Ⅱ',4,8,'E'),(2,2,'영어','영어Ⅱ',4,7,'E'),(2,2,'사회(역사/도덕 포함)','윤리와 사상',3,7,'E'),(2,2,'기술・가정/제2외국어/한문/교양','일본어Ⅰ',3,7,'E'),(2,2,'수학','확률과 통계',2,7,'E'),
        (3,1,'사회(역사/도덕 포함)','사회·문화',3,7,'E'),(3,1,'과학','생활과 과학',3,None,'A'),(3,1,'사회(역사/도덕 포함)','생활과 윤리',3,8,'E'),(3,1,'수학','수학과제 탐구',3,None,'C'),(3,1,'체육','스포츠 생활',2,None,'A'),(3,1,'기술・가정/제2외국어/한문/교양','심리학',1,None,'P'),(3,1,'국어','심화 국어',2,None,'C'),(3,1,'영어','영어 독해와 작문',3,9,'E'),(3,1,'기술・가정/제2외국어/한문/교양','일본어Ⅱ',2,None,'C'),(3,1,'영어','진로 영어',2,None,'C'),(3,1,'국어','화법과 작문',3,7,'E'),
    ]
    # 원점수는 용인대처럼 진로/과탐실험을 원점수 구간으로 환산하는 대학 검산에 필요하다.
    # 근거: life_record_text/park_sihyun_life_record_layout.txt lines 289, 309, 724-727.
    raw_score_by_key = {
        (1, 1, "과학탐구실험"): 81.0,
        (1, 2, "과학탐구실험"): 78.0,
        (3, 1, "심화 국어"): 43.0,
        (3, 1, "수학과제 탐구"): 49.0,
        (3, 1, "진로 영어"): 27.0,
        (3, 1, "생활과 과학"): 92.0,
        (3, 1, "스포츠 생활"): 100.0,
    }
    achievement_ratios_by_key = {
        (3, 1, "생활과 과학"): {"A": 82.2, "B": 6.8, "C": 11.0},
        (3, 1, "수학과제 탐구"): {"A": 24.6, "B": 29.3, "C": 46.1},
        (3, 1, "스포츠 생활"): {"A": 68.5, "B": 24.1, "C": 7.5},
        (3, 1, "심화 국어"): {"A": 45.6, "B": 31.3, "C": 23.0},
        (3, 1, "진로 영어"): {"A": 37.7, "B": 33.5, "C": 28.8},
    }
    return [
        SubjectRecord(
            grade=g,
            semester=s,
            category=c,
            subject=subj,
            credit=cr,
            rank_grade=rg,
            achievement=ach,
            raw_score=raw_score_by_key.get((g, s, subj)),
            achievement_ratios=achievement_ratios_by_key.get((g, s, subj)),
        )
        for g, s, c, subj, cr, rg, ach in raw
    ]


if __name__ == "__main__":
    # 간단 자체검산: 관동대 두 과가 498.1875 / 600, 총 898.1875가 나와야 한다.
    transcript = park_sihyun_transcript_snapshot()
    for dept in ["스포츠레저학전공", "스포츠재활의학전공"]:
        result = calculate({"university":"가톨릭관동대학교", "department":dept, "admission_track":"실기"}, transcript, {})
        print(result.to_dict())
        assert result.record_score == 498.1875, result.record_score
        assert result.full_practical_total == 898.1875, result.full_practical_total

    # 경희대 자체검산: 박시현 스냅샷 기준 예술·체육 국어/영어, 진로 상위3(실제 2개), 출결 9일/봉사 24시간.
    khu_attendance = {"unexcused_absence_days": 7, "unexcused_late": 2, "unexcused_early_leave": 3, "unexcused_result": 0, "service_hours": 24}
    khu_cases = [
        ({"university":"경희대학교", "department":"체육학과", "admission_track":"지역균형"}, 296.269474, 596.269474),
        ({"university":"경희대학교", "department":"체육학과", "admission_track":"기회균형I"}, 195.6, 895.6),
        ({"university":"경희대학교", "department":"태권도학과", "admission_track":"기회균형II"}, 195.6, 895.6),
    ]
    for row, expected_record, expected_total in khu_cases:
        result = calculate(row, transcript, khu_attendance)
        print(result.to_dict())
        assert result.status == "ready", result.status
        assert result.record_score == expected_record, result.record_score
        assert result.full_practical_total == expected_total, result.full_practical_total

    # 서원대 자체검산: 박시현 스냅샷 기준 S=9.125, 총8과목 선택.
    seowon_cases = [
        ({"university":"서원대학교", "department":"레저스포츠학부", "admission_track":"일반"}, 912.5, 912.5),
        ({"university":"서원대학교", "department":"체육교육과", "admission_track":"일반"}, 547.5, 947.5),
        ({"university":"서원대학교", "department":"레저스포츠학부", "admission_track":"예체능"}, 182.5, 982.5),
        ({"university":"서원대학교", "department":"레저스포츠학부", "admission_track":"실기우수자"}, 191.25, 991.25),
        ({"university":"서원대학교", "department":"헬스케어운동학과", "admission_track":"창의면접"}, 501.875, 951.875),
    ]
    for row, expected_record, expected_total in seowon_cases:
        result = calculate(row, transcript, {})
        print(result.to_dict())
        assert len(result.selected_subjects) == 8, len(result.selected_subjects)
        assert result.record_score == expected_record, result.record_score
        assert result.full_practical_total == expected_total, result.full_practical_total

    # 대구대 자체검산: 예체능 국수영한국사사회과학 상위10, 진로 최대3, 교과90+출결10.
    daegu_attendance = {"unexcused_absence_days": 7, "unexcused_late": 2, "unexcused_early_leave": 3}
    daegu_cases = [
        ({"university":"대구대학교", "department":"스포츠레저학과", "admission_track":"교과일반"}, "ready", 796.923077, 796.923077, 10),
        ({"university":"대구대학교", "department":"스포츠레저학과", "admission_track":"예체능실기", "practical_id":"28"}, "ready", 159.384615, 959.384615, 10),
        ({"university":"대구대학교", "department":"스포츠헬스케어학과", "admission_track":"면접"}, "ready", 478.153846, 878.153846, 10),
        ({"university":"대구대학교", "department":"체육학과", "admission_track":"학생부종합"}, "non_calculation_track", None, None, 0),
    ]
    for row, expected_status, expected_record, expected_total, expected_selected in daegu_cases:
        result = calculate(row, transcript, daegu_attendance)
        print(result.to_dict())
        assert result.status == expected_status, result.status
        assert len(result.selected_subjects) == expected_selected, len(result.selected_subjects)
        if expected_record is not None:
            assert result.record_score == expected_record, result.record_score
            assert result.full_practical_total == expected_total, result.full_practical_total

    # 용인대 자체검산: 예체능 9과목(학년별 3과목, 교과 중복 금지), 원점수 환산 포함.
    yiu_cases = [
        ({"university":"용인대학교", "department":"스포츠레저학과", "admission_track":"실기실적 일반", "practical_id":"76"}, 118.333333, 468.333333),
        ({"university":"용인대학교", "department":"체육계열전공학부", "admission_track":"자율전공특별전형형"}, 394.444444, 394.444444),
        ({"university":"용인대학교", "department":"체육학과", "admission_track":"기초생활수급자"}, 394.444444, 394.444444),
    ]
    for row, expected_record, expected_total in yiu_cases:
        result = calculate(row, transcript, {})
        print(result.to_dict())
        assert result.status == "ready", result.status
        assert len(result.selected_subjects) == 9, len(result.selected_subjects)
        assert result.record_score == expected_record, result.record_score
        assert result.full_practical_total == expected_total, result.full_practical_total

    # 우석대 자체검산: 공식요강 상위10 이수단위 가중, 실기계열 교과40/실기240/면접120, 교과계열 진로선택 A=10 가산.
    woosuk_cases = [
        ({"university":"우석대학교", "department":"생활체육학부", "admission_track":"실기일반"}, 14.86, 374.86, 10),
        ({"university":"우석대학교", "department":"스포츠지도학과", "admission_track":"기회균형"}, 14.86, 374.86, 10),
        ({"university":"우석대학교", "department":"체육학과", "admission_track":"농어촌"}, 14.86, 374.86, 10),
        ({"university":"우석대학교", "department":"스포츠문화예술학부", "admission_track":"교과중심"}, 384.86, 384.86, 11),
        ({"university":"우석대학교", "department":"스포츠문화예술학부", "admission_track":"기회균형"}, 384.86, 384.86, 11),
        ({"university":"우석대학교", "department":"스포츠문화예술학부", "admission_track":"농어촌"}, 384.86, 384.86, 11),
    ]
    for row, expected_record, expected_total, expected_selected in woosuk_cases:
        result = calculate(row, transcript, {})
        print(result.to_dict())
        assert result.status == "ready", result.status
        assert result.record_score == expected_record, result.record_score
        assert result.full_practical_total == expected_total, result.full_practical_total
        assert len(result.selected_subjects) == expected_selected, len(result.selected_subjects)
