from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "순천대학교"
FORMULA_KEY = "SUNCHON_2027_PRACTICAL_RECORD250_PRACTICAL750"
PDF_PATH = "source_files/pdfs_official/순천대학교/2027_순천대학교_수시모집요강.pdf"
PDF_SHA256 = "873c6d1aa3391638855d0b99559a39d52042a0c0486b5417075d8a0a2fba9bc4"
ALLOWED_GROUPS = {"국어", "영어", "수학", "사회", "과학"}
CAREER_BONUS = {"A": 0.5, "B": 0.3, "C": 0.1}
VIOLENCE = {1: 100.0, 2: 100.0, 3: 130.0, 4: 130.0, 5: 130.0, 6: 170.0, 7: 170.0, 8: 200.0, 9: 200.0}


def calc_sunchon_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls("practical_absent_ineligible", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, None, None, None, None, [], FORMULA_KEY, _evidence(), ["실기고사 결시자는 불합격 처리"])

    selected, average_grade, career_bonus, warnings = _record_subjects(transcript, attendance, normalize_category)
    if not selected:
        return result_cls("missing_record_subjects", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, 250.0, 750.0, None, None, [], FORMULA_KEY, _evidence(), ["반영교과 석차등급 과목이 없어 교과성적 산출 불가"])

    record_score = min(250.0, max(0.0, _round2((9.0 - average_grade) * (250.0 / 8.0) + career_bonus)))
    practical_score = _practical_score(attendance)
    violence_deduction, measure = _school_violence(attendance)
    if measure:
        selected.append({"category": "학교폭력", "subject": f"조치사항 {measure}호 최고 감점", "point": -violence_deduction})
    total = max(0.0, _round2(record_score + practical_score - violence_deduction))
    return result_cls("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record_score, 250.0, practical_score, total, average_grade, selected, FORMULA_KEY, _evidence(), warnings)


def _record_subjects(
    transcript: List[Any],
    attendance: Dict[str, Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float, float, List[str]]:
    regular: List[Dict[str, Any]] = []
    career: List[Tuple[float, Dict[str, Any]]] = []
    for item in transcript:
        if not _include_semester(item, attendance):
            continue
        group = _group(item, normalize_category)
        if group not in ALLOWED_GROUPS:
            continue
        credit = _to_float(getattr(item, "credit", 1), 1.0)
        if credit <= 0:
            continue
        rank_grade = getattr(item, "rank_grade", None)
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if rank_grade not in (None, ""):
            grade = int(float(rank_grade))
            if 1 <= grade <= 9:
                regular.append(_row(item, group, credit, grade))
        elif achievement in CAREER_BONUS:
            career.append((CAREER_BONUS[achievement], _row(item, group, credit, achievement)))
    if not regular:
        return [], 0.0, 0.0, []
    credit_sum = sum(item["credit"] for item in regular)
    average = _round6(sum(item["converted_grade"] * item["credit"] for item in regular) / credit_sum)
    bonus = _career_bonus(career, average)
    selected = list(regular)
    selected.extend(item for _, item in sorted(career, key=lambda pair: -pair[0])[:3])
    return selected, average, bonus, []


def _include_semester(item: Any, attendance: Dict[str, Any]) -> bool:
    if attendance.get("include_all_semesters") or attendance.get("is_graduate"):
        return True
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= (3, 1)


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    normalized = normalize_category(str(getattr(item, "category", "") or ""))
    if normalized == "한국사":
        return "기타"
    if normalized in ALLOWED_GROUPS:
        return normalized
    return "기타"


def _row(item: Any, group: str, credit: float, converted_grade: Any) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": getattr(item, "subject", ""),
        "credit": credit,
        "converted_grade": converted_grade,
    }


def _career_bonus(career: List[Tuple[float, Dict[str, Any]]], average_grade: float) -> float:
    if len(career) >= 3:
        return _round2(sum(point for point, _ in sorted(career, key=lambda pair: -pair[0])[:3]))
    if average_grade <= 1:
        return 1.5
    if average_grade >= 8:
        return 0.3
    return _round2(1.5 - 0.15 * int(average_grade))


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _round2(min(750.0, max(0.0, float(attendance["practical_score"]))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _round2(min(750.0, max(0.0, sum(float(value or 0) for value in scores.values()))))
    if isinstance(scores, list):
        return _round2(min(750.0, max(0.0, sum(float(value or 0) for value in scores[:4]))))
    return 750.0


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, int | None]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    if not measures:
        return 0.0, None
    measure = max(measures, key=lambda item: VIOLENCE.get(item, 0.0))
    return VIOLENCE.get(measure, 0.0), measure


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _round6(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "입학처 모집요강 다운로드 https://www.scnu.ac.kr/upload/download/iphak/2027susi_0601.pdf 와 active PDF SHA 일치",
        "p.37: 실기 전형 사회체육학전공 11명, 교과성적 25%(250점) + 실기고사 75%(750점), 총점 1,000점, 수능최저 없음",
        "p.41: 2027년 2월 졸업예정자는 3학년 1학기까지, 국어/영어/수학/사회(도덕 포함)/과학 석차등급과 이수단위 반영",
        "p.42: 교과성적 = [(9 - 반영교과목 전체 평균등급) x (250/8)] + 진로선택 가산점",
        "p.42-p.43: 진로선택 가산점은 성취도 A=0.5/B=0.3/C=0.1 상위 3과목, 3과목 미만은 전체 석차등급 구간별 1.5~0.3점",
        "p.47-p.48: 사회체육학 기초체력검사 1.2m 사이드스텝, 서전트 점프, 좌전굴, 윗몸 일으키기, 4종목 총 750점",
        "p.38: 학교폭력 감점 1~2호 100점, 3~5호 130점, 6~7호 170점, 8~9호 200점; 복수 조치는 감점점수가 가장 높은 조치 반영",
    ]
