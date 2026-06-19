from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "영산대학교"
FORMULA_KEY = "YEONGSAN_2027_LEISURE_SPORTS_RECORD300_PRACTICAL700"
PDF_PATH = "source_files/pdfs_official/영산대학교/2027_영산대학교_수시모집요강.pdf"
PDF_SHA256 = "af7d3a619ec1bfa39c4c2b5adbdbd002a00d377afc75a1014aa040b4141151c7"
ALLOWED_GROUPS = {"국어", "영어", "수학", "사회", "과학", "한국사", "체육"}
GRADE_POINTS = {1: 37.5, 2: 36.75, 3: 36.375, 4: 36.0, 5: 35.625, 6: 35.25, 7: 34.5, 8: 33.75, 9: 33.0}
CAREER_GRADES = {"A": 1, "B": 3, "C": 5}
VIOLENCE_RATES = {1: 0.0, 2: 0.0, 3: 0.0, 4: 0.01, 5: 0.01, 6: 0.03, 7: 0.03, 8: 0.05, 9: 0.05}


def calc_yeongsan_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    result_cls: Any,
    normalize_category: Callable[[str], str],
) -> Any:
    selected, record_score, avg_grade, warnings = _record_score(transcript, normalize_category)
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return result_cls("practical_absent_ineligible", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), None, 300.0, 700.0, None, avg_grade, selected, FORMULA_KEY, _evidence(), ["실기고사 결시자 및 미응시자는 불합격"])

    practical_score = _practical_score(attendance)
    violence_deduction, violence_warning = _school_violence_deduction(attendance)
    if violence_warning:
        warnings.append(violence_warning)
    if violence_deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 감점률", "point": -violence_deduction})
    total = max(0.0, _round2(record_score + practical_score - violence_deduction))
    return result_cls("ready", UNIVERSITY, row.get("department", ""), row.get("admission_track", ""), record_score, 300.0, practical_score, total, avg_grade, selected, FORMULA_KEY, _evidence(), warnings)


def _record_score(
    transcript: List[Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float, float, List[str]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for item in transcript:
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
            if grade in GRADE_POINTS:
                regular.append(_row(item, group, grade, credit, False))
        elif achievement in CAREER_GRADES:
            career.append(_row(item, group, CAREER_GRADES[achievement], credit, True))
    candidates = regular + sorted(career, key=lambda item: (-item["point"], item["subject"]))[:2]
    selected = sorted(candidates, key=lambda item: (-item["point"], -item["credit"], item["grade"], item["semester"], item["subject"]))[:8]
    while len(selected) < 8:
        selected.append({
            "grade": None,
            "semester": None,
            "category": "부족과목",
            "subject": "부족과목9등급",
            "credit": 1.0,
            "converted_grade": 9,
            "point": GRADE_POINTS[9],
        })
        warnings.append("반영과목 부족분은 공식요강에 따라 9등급 부여")
    avg_grade = sum(item["converted_grade"] for item in selected) / len(selected)
    record_score = sum(item["point"] for item in selected)
    return selected, _round3(record_score), _round6(avg_grade), warnings


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "").strip()
    subject = str(getattr(item, "subject", "") or "").strip()
    if raw == "한국사" or subject == "한국사":
        return "한국사"
    if raw.startswith("체육") or "체육" in subject:
        return "체육"
    normalized = normalize_category(raw)
    return normalized if normalized in ALLOWED_GROUPS else "기타"


def _row(item: Any, group: str, grade: int, credit: float, is_career: bool) -> Dict[str, Any]:
    return {
        "grade": int(getattr(item, "grade", 0) or 0),
        "semester": int(getattr(item, "semester", 0) or 0),
        "category": group,
        "subject": getattr(item, "subject", ""),
        "credit": credit,
        "converted_grade": grade,
        "point": GRADE_POINTS[grade],
        "career_subject": is_career,
    }


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _round2(min(700.0, max(0.0, float(attendance["practical_score"]))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        return _round2(min(700.0, max(600.0, sum(float(value or 0) for value in list(scores.values())[:2]))))
    if isinstance(scores, list):
        return _round2(min(700.0, max(600.0, sum(float(value or 0) for value in scores[:2]))))
    return 700.0


def _school_violence_deduction(attendance: Dict[str, Any]) -> Tuple[float, str | None]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    if not measures:
        return 0.0, None
    if len(measures) > 1:
        return 0.0, "학교폭력 복수 조치사항 감점 방식은 공식요강에 명시되지 않아 자동 감점 미적용"
    return _round2(1000.0 * VIOLENCE_RATES.get(measures[0], 0.0)), None


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _round3(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _round6(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))


def _evidence() -> List[str]:
    return [
        f"{UNIVERSITY} 입학처 공식 2027 수시모집요강: {PDF_PATH}",
        f"공식 PDF SHA256: {PDF_SHA256}",
        "공식 다운로드 https://www.ysu.ac.kr/ipsi/ajx_json/UploadMgr/downloadRun.do?qcode=Q29udGVudE1nciwzOTE1MDUsWQ== 와 active PDF SHA 일치",
        "p.4 및 p.12: 실기전형은 학생부 교과 30%(300점/264점) + 실기 70%(700점/600점), 총점 1,000점/864점",
        "p.12: 레저스포츠관광학과 실기전형 모집 6명, 수능 최저학력기준 없음",
        "p.20-p.21: 제자리멀리뛰기 350점 + 메디신볼던지기 350점 = 실기총점 700점",
        "p.24-p.25: 체능계열은 국어/영어/수학/사회/과학/한국사/체육 중 상위 8과목, 진로선택 최대 2과목, 부족 과목은 9등급 부여",
        "p.25: 실기전형 학생부 30% 반영점수표 1등급 300점, 9등급 264점",
        "p.26: 학교폭력 조치사항 감점률 1~3호 0%, 4~5호 1%, 6~7호 3%, 8~9호 5%",
    ]
