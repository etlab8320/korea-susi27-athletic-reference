from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "숙명여자대학교"
FORMULA_KEY = "SOOKMYUNG_2027_ART_CREATIVE_PE_RECORD400_PRACTICAL600"
PDF_PATH = "source_files/pdfs_official/숙명여자대학교/2027_숙명여자대학교_수시모집요강.pdf"
PDF_SHA256 = "509ce2c9201ff9a6e94ee93ce3ce966bae5f52dacba42515291d73366656029a"
REQUIRED_GROUPS = ("국어", "영어", "사회")
CAREER_GRADES = {"A": 1, "B": 3, "C": 5}
VIOLENCE_DEDUCTION = {1: 1.0, 2: 10.0, 3: 10.0, 4: 30.0, 5: 40.0, 6: 50.0, 7: 50.0, 8: 100.0, 9: 100.0}


def calc_sookmyung_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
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
            FORMULA_KEY,
            _evidence(),
            ["실기시험 결시자는 불합격 처리"],
        )

    selected, converted_grade, warnings, missing = _record_subjects(transcript, normalize_category)
    if missing:
        return result_cls(
            "missing_required_subjects_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            400.0,
            600.0,
            None,
            None,
            selected,
            FORMULA_KEY,
            _evidence(),
            [f"반영교과 미이수: {', '.join(missing)}"],
        )

    record_score = _round6((11.0 - converted_grade) * 40.0)
    practical_score = _practical_score(attendance)
    violence_deduction, measures = _school_violence(attendance)
    if measures:
        selected.append({
            "category": "학교폭력",
            "subject": f"조치사항 {','.join(str(item) for item in measures)}호 전형총점 감점",
            "point": -violence_deduction,
            "source": "official_cumulative_deduction_capped_100",
        })
    total = max(0.0, _round6(record_score + practical_score - violence_deduction))
    return result_cls(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        400.0,
        practical_score,
        total,
        converted_grade,
        selected,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _record_subjects(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float, List[str], List[str]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    seen = {group: False for group in REQUIRED_GROUPS}
    warnings: List[str] = []
    for item in transcript:
        group = _group(item, normalize_category)
        if group not in REQUIRED_GROUPS:
            continue
        credit = _to_float(getattr(item, "credit", 1), 1.0)
        if credit <= 0:
            continue
        seen[group] = True
        rank_grade = getattr(item, "rank_grade", None)
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if rank_grade not in (None, ""):
            grade = int(float(rank_grade))
            if 1 <= grade <= 9:
                regular.append(_subject_row(item, group, credit, grade, "regular_rank_grade"))
            continue
        if achievement in CAREER_GRADES:
            career.append(_subject_row(item, group, credit, CAREER_GRADES[achievement], "career_achievement_grade"))
        elif achievement:
            warnings.append(f"진로선택 성취도 미반영: {item.grade}-{item.semester} {item.subject}({achievement})")

    missing = [group for group, exists in seen.items() if not exists]
    if missing:
        return regular + career, 0.0, warnings, missing
    if not regular:
        return regular + career, 0.0, warnings, ["석차등급 과목"]

    regular_avg = _weighted_grade(regular)
    selected = list(regular)
    if career:
        career_avg = _weighted_grade(career)
        converted = regular_avg * 0.8 + career_avg * 0.2
        selected.extend(career)
    else:
        converted = regular_avg
    return selected, _round6(converted), warnings, []


def _subject_row(item: Any, group: str, credit: float, converted_grade: int, source: str) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": getattr(item, "subject", ""),
        "credit": credit,
        "converted_grade": converted_grade,
        "source": source,
    }


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw_category = str(getattr(item, "category", "") or "").strip()
    raw_subject = str(getattr(item, "subject", "") or "").strip()
    raw = f"{raw_category} {raw_subject}"
    if "제2외국어" in raw or "한문" in raw:
        return "기타"
    if "영어" in raw or "외국어(영어)" in raw:
        return "영어"
    normalized = normalize_category(raw_category)
    if normalized == "한국사":
        return "사회"
    if normalized in {"국어", "사회"}:
        return normalized
    return "기타"


def _weighted_grade(rows: List[Dict[str, Any]]) -> float:
    credit_sum = sum(float(row["credit"]) for row in rows)
    if credit_sum <= 0:
        return 0.0
    return sum(float(row["converted_grade"]) * float(row["credit"]) for row in rows) / credit_sum


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _round6(_practical_bounds(float(attendance["practical_score"])))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _round6(_practical_bounds(sum(float(value or 0) for value in scores.values())))
    if isinstance(scores, list):
        return _round6(_practical_bounds(sum(float(value or 0) for value in scores)))
    return 600.0


def _practical_bounds(value: float) -> float:
    return min(600.0, max(120.0, value))


def _school_violence(attendance: Dict[str, Any]) -> Tuple[float, List[int]]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    deduction = sum(VIOLENCE_DEDUCTION.get(measure, 0.0) for measure in measures)
    return min(100.0, deduction), measures


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _round6(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "입학처 downLoad.asp 공식 다운로드와 active PDF SHA 일치",
        "p.27: 예능창의인재 체육교육과 일괄합산, 실기 60% + 학생부(교과) 40%, 총점 1,000, 수능최저 없음",
        "p.27: 실기 최고/최저 600/120, 학생부(교과) 최고/최저 400/80",
        "p.27-p.28: 공통실기 허들 110, 높이뛰기 110, 물구나무 서서 앞구르기/핸드스프링 200, 선택실기 축구/농구/배구/핸드볼 중 택1 180",
        "p.44: 예체능계 반영교과는 국어, 외국어(영어), 사회(역사/도덕, 한국사 포함); 제2외국어 제외",
        "p.44: 석차등급 과목은 이수단위 가중 평균 80%, 진로선택 성취도 A=1/B=3/C=5 가중 평균 20%; 진로선택 없으면 석차등급 과목 100%",
        "p.44: 체육교육과 학생부(교과) 성적 = (11 - 환산석차등급) x 40",
        "p.48: 실기/실적 학교폭력 정량 감점 1호 1점, 2~3호 10점, 4호 30점, 5호 40점, 6~7호 50점, 8~9호 100점; 복수 조치는 최대 100점 범위 내 중복 감점",
    ]
