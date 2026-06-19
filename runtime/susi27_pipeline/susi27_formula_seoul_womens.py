from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "서울여자대학교"
COURSE_FORMULA_KEY = "SWU_2027_SPORTS_RECORD60_PRACTICAL40"
PRACTICAL_FORMULA_KEY = "SWU_2027_SPORTS_PRACTICAL60_RECORD40"
NON_CALC_KEY = "SWU_2027_NON_CALCULATION_TRACK"
PDF_PATH = "source_files/pdfs_official/서울여자대학교/2027_서울여자대학교_수시모집요강.pdf"
PDF_SHA256 = "7a1d863fd0d54cf8f8836608730e7462f7f54b6281cb97cc0980a1f928f7b174"
ALLOWED_GROUPS = {"국어", "수학", "영어", "사회", "과학"}
COURSE_GRADE_POINTS = {1: 60.0, 2: 59.0, 3: 58.0, 4: 57.0, 5: 55.0, 6: 52.0, 7: 46.0, 8: 38.0, 9: 30.0}
PRACTICAL_GRADE_POINTS = {1: 40.0, 2: 39.0, 3: 38.0, 4: 37.0, 5: 35.0, 6: 33.0, 7: 28.0, 8: 25.0, 9: 0.0}


def _config(row: Dict[str, Any]) -> Dict[str, Any] | None:
    track = str(row.get("admission_track", "") or "")
    if track == "교과우수자전형_체육":
        return {
            "formula_key": COURSE_FORMULA_KEY,
            "grade_points": COURSE_GRADE_POINTS,
            "record_full": 60.0,
            "practical_full": 40.0,
            "evidence": [
                "p.33: 학생부교과(교과우수자전형_체육) 학생부 교과성적 60% + 실기 40%, 총 100점",
                "p.46: 교과우수자전형_체육 등급점수 1=60, 2=59, 3=58, 4=57, 5=55, 6=52, 7=46, 8=38, 9=30",
            ],
        }
    if track == "실기우수자전형_체육":
        return {
            "formula_key": PRACTICAL_FORMULA_KEY,
            "grade_points": PRACTICAL_GRADE_POINTS,
            "record_full": 40.0,
            "practical_full": 60.0,
            "evidence": [
                "p.39: 실기/실적(실기우수자전형_체육) 실기 60% + 학생부 교과성적 40%, 총 100점",
                "p.46: 실기/실적(실기우수자전형_체육) 등급점수 1=40, 2=39, 3=38, 4=37, 5=35, 6=33, 7=28, 8=25, 9=0",
            ],
        }
    return None


def calc_swu_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    if _is_non_calculation_track(row):
        return result_cls(
            "non_calculation_track",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            None,
            None,
            None,
            None,
            [],
            NON_CALC_KEY,
            _non_calc_evidence(),
            ["student_record_qualitative_evaluation"],
        )

    config = _config(row)
    if config is None:
        return result_cls(
            "swu_unsupported_track",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            None,
            None,
            None,
            None,
            [],
            NON_CALC_KEY,
            _non_calc_evidence(),
            ["서울여대 체육 교과/실기 산출 대상 전형이 아니어서 체육 추천 계산에서 제외"],
        )

    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls(
            "practical_absent_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            None,
            None,
            None,
            None,
            [],
            str(config["formula_key"]),
            _evidence(config),
            ["실기고사 결시자는 불합격 처리"],
        )

    selected, record_score, average_grade, warnings = _record_score(transcript, normalize_category, config)
    practical_score = _practical_score(attendance, config)
    violence_deduction, violence_ineligible, measure = _school_violence(attendance)
    if violence_ineligible:
        selected.append({"category": "학교폭력", "subject": f"조치사항 {measure}호 부적격", "point": None})
        return result_cls(
            "school_violence_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            record_score,
            float(config["record_full"]),
            practical_score,
            None,
            average_grade,
            selected,
            str(config["formula_key"]),
            _evidence(config),
            ["학교폭력 조치사항 7~9호는 부적격 처리"],
        )
    if measure:
        selected.append({"category": "학교폭력", "subject": f"조치사항 {measure}호 총점 감점", "point": -violence_deduction})
    total = _round2(record_score + practical_score - violence_deduction)
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        float(config["record_full"]),
        practical_score,
        total,
        average_grade,
        selected,
        str(config["formula_key"]),
        _evidence(config),
        warnings,
    )


def _is_non_calculation_track(row: Dict[str, Any]) -> bool:
    track = str(row.get("admission_track", ""))
    score_logic = _json_field(row, "score_logic_json")
    readiness = str(score_logic.get("calculation_readiness", ""))
    return "종합" in readiness or "non_calculation" in readiness or (("바롬" in track or "바름" in track) and "면접" in track)


def _record_score(transcript: List[Any], normalize_category: Callable[[str], str], config: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], float, float | None, List[str]]:
    selected: List[Dict[str, Any]] = []
    warnings: List[str] = []
    weighted_score_sum = Decimal("0")
    weighted_grade_sum = Decimal("0")
    credit_sum = Decimal("0")
    for item in transcript:
        if (int(item.grade), int(item.semester)) > (3, 1):
            continue
        group = normalize_category(item.category)
        if group == "한국사" or group not in ALLOWED_GROUPS:
            continue
        if item.rank_grade is None:
            if item.achievement:
                warnings.append(f"진로/성취 과목 미반영: {item.grade}-{item.semester} {item.subject}({item.achievement})")
            continue
        rank_grade = int(item.rank_grade)
        grade_points = config["grade_points"]
        if rank_grade not in grade_points:
            continue
        credit = Decimal(str(item.credit or 1))
        point = Decimal(str(grade_points[rank_grade]))
        weighted_score_sum += point * credit
        weighted_grade_sum += Decimal(rank_grade) * credit
        credit_sum += credit
        selected.append({
            "grade": item.grade,
            "semester": item.semester,
            "category": group,
            "subject": item.subject,
            "credit": float(credit),
            "converted_grade": rank_grade,
            "point": float(point),
            "source": "official_all_rank_grade_subjects",
        })
    if credit_sum <= 0:
        return selected, 0.0, None, ["반영 가능한 석차등급 과목 없음"]
    record_score = _round2_decimal(weighted_score_sum / credit_sum)
    average_grade = _round6_decimal(weighted_grade_sum / credit_sum)
    return selected, record_score, average_grade, warnings


def _practical_score(attendance: Dict[str, Any], config: Dict[str, Any]) -> float:
    practical_full = float(config["practical_full"])
    if attendance.get("practical_score") not in (None, ""):
        return _round2(min(practical_full, max(0.0, float(attendance["practical_score"]))))
    if attendance.get("practical_raw_average") not in (None, ""):
        return _practical_from_raw([attendance["practical_raw_average"]], practical_full)
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _practical_from_raw(scores.values(), practical_full)
    if isinstance(scores, list):
        return _practical_from_raw(scores, practical_full)
    return practical_full


def _practical_from_raw(values: Any, practical_full: float) -> float:
    raw_scores = [min(100.0, max(0.0, float(value or 0))) for value in values]
    if not raw_scores:
        return practical_full
    average = sum(raw_scores[:3]) / min(3, len(raw_scores))
    if practical_full == 40.0:
        return _round2(20.0 + average * 0.2)
    return _round2(average / 100.0 * practical_full)


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, bool, int | None]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    if not measures:
        return 0.0, False, None
    measure = max(measures)
    if measure >= 7:
        return 0.0, True, measure
    if measure >= 4:
        return 20.0, False, measure
    if measure >= 2:
        return 10.0, False, measure
    return 0.0, False, measure


def _json_field(row: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = row.get(key)
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value:
        return json.loads(value)
    return {}


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _round2_decimal(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _round6_decimal(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def _evidence(config: Dict[str, Any]) -> List[str]:
    return [
        f"{UNIVERSITY} 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        *config["evidence"],
        "p.33: 학교폭력 1호 감점 없음, 2~3호 총점 10점 감점, 4~6호 총점 20점 감점, 7~9호 부적격",
        "p.45-p.46: 반영기간 1학년 1학기~3학년 1학기, 국어/수학/영어/사회/과학, 한국사는 사회교과 제외, 교과별 전체 과목, 학년별 비율 없음",
        "p.46: 석차등급 표기 과목만 반영, 교과점수 = sum(등급점수 x 이수학점) / sum(이수학점), 셋째 자리 반올림",
    ]


def _non_calc_evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.14: 바롬인재면접전형은 1단계 서류평가 100%, 2단계 1단계 50% + 면접 50%",
        "p.14: 서류평가와 면접평가는 학교생활기록부 기반 정성 종합평가",
        "p.48: 학생부종합전형 평가요소는 정성평가 구조이므로 자동 교과 환산 산식 대상이 아님",
    ]
