from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Tuple


UNIVERSITY = "안양대학교"
FORMULA_KEY = "ANYANG_2027_SPORTS_SCIENCE_RECORD400_PRACTICAL600"
NOT_IN_GUIDE_KEY = "ANYANG_2027_NOT_IN_OFFICIAL_GUIDE"
PDF_PATH = "source_files/pdfs_official/안양대학교/2027_안양대학교_수시모집요강.pdf"
PDF_SHA256 = "37291f2a73f27b90cd8d71b5349fcb4e154047b2829f3426a5f6a3d9860a8751"
ALLOWED_GROUPS = {"국어", "수학", "영어", "사회", "한국사"}
GRADE_POINTS = {1: 100.0, 2: 95.0, 3: 90.0, 4: 85.0, 5: 80.0, 6: 65.0, 7: 50.0, 8: 30.0, 9: 0.0}
VIOLENCE_DEDUCTION_100_SCALE = {1: 0.0, 2: 0.0, 3: 0.0, 4: 3.0, 5: 3.0, 6: 5.0, 7: 5.0, 8: 10.0, 9: 10.0}


def calc_anyang_2027(
    row: Dict[str, Any],
    transcript: List[Any],
    attendance: Dict[str, Any],
    non_calculation_result: Any,
    stored_plugin: Any,
) -> Any:
    """안양대 공식 모집표에 없는 잔존 행 차단 및 스포츠과학과 산출."""
    if row.get("source_status") == "not_in_2027_official_guide":
        evidence = [
            "안양대학교 2027 수시모집요강 p.4 모집단위 및 전형별 모집인원: 스포츠과학과 실기우수자 22명",
            "안양대학교 2027 수시모집요강 p.16 실기/실적 실기우수자 모집단위: 공연예술전공 14, 음악융합예술전공 13, 스포츠과학과 22",
            "안양대학교 2027 수시모집요강에는 스포츠계열자유전공 실기우수자 모집 행이 없음",
        ]
        return non_calculation_result(
            row,
            UNIVERSITY,
            NOT_IN_GUIDE_KEY,
            evidence,
            "공식 2027 수시모집요강 모집표에 해당 모집단위/전형 조합이 없어 자동 산출 금지",
        )

    if row.get("department") != "스포츠과학과" or row.get("admission_track") != "실기우수자":
        return stored_plugin(row, transcript, attendance, UNIVERSITY, FORMULA_KEY, PDF_PATH)

    from susi27_university_formula_plugins import FormulaResult, normalize_category

    selected, record_score, avg_grade, warnings = _record_score(transcript, attendance, normalize_category)
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return FormulaResult(
            "practical_absent_ineligible",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            400.0,
            600.0,
            None,
            avg_grade,
            selected,
            FORMULA_KEY,
            _evidence(),
            ["실기고사 불참자는 입학 전형에서 제외하고 결격 처리"],
        )
    if not selected:
        return FormulaResult(
            "missing_record_subjects",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            None,
            400.0,
            600.0,
            None,
            None,
            [],
            FORMULA_KEY,
            _evidence(),
            ["반영 가능한 석차등급 교과목이 없어 학생부 교과성적 산출 불가"],
        )

    practical_score = _practical_score(attendance)
    violence_deduction = _school_violence_deduction(attendance)
    if violence_deduction:
        selected.append({"category": "학교폭력", "subject": "조치사항 합산 감점", "point": -violence_deduction})
    total = max(0.0, _round2(record_score + practical_score - violence_deduction))
    return FormulaResult(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        record_score,
        400.0,
        practical_score,
        total,
        avg_grade,
        selected,
        FORMULA_KEY,
        _evidence(),
        warnings,
    )


def _record_score(
    transcript: List[Any],
    attendance: Dict[str, Any],
    normalize_category: Callable[[str], str],
) -> Tuple[List[Dict[str, Any]], float | None, float | None, List[str]]:
    subjects: List[Dict[str, Any]] = []
    warnings: List[str] = []
    for item in transcript:
        if not _include_semester(item, attendance):
            continue
        group = _group(item, normalize_category)
        if group not in ALLOWED_GROUPS:
            continue
        rank_grade = getattr(item, "rank_grade", None)
        achievement = str(getattr(item, "achievement", "") or "").strip().upper()
        if rank_grade in (None, ""):
            if achievement:
                warnings.append(f"진로/성취 과목 미반영: {getattr(item, 'grade', '')}-{getattr(item, 'semester', '')} {getattr(item, 'subject', '')}({achievement})")
            continue
        grade = int(float(rank_grade))
        if grade not in GRADE_POINTS:
            continue
        credit = _to_float(getattr(item, "credit", 1), 1.0)
        if credit <= 0:
            continue
        point_100 = GRADE_POINTS[grade]
        subjects.append({
            "grade": int(getattr(item, "grade", 0) or 0),
            "semester": int(getattr(item, "semester", 0) or 0),
            "category": group,
            "subject": getattr(item, "subject", ""),
            "credit": credit,
            "converted_grade": grade,
            "point": point_100 * 4.0,
            "point_100_scale": point_100,
        })
    selected = sorted(subjects, key=lambda item: (-item["point_100_scale"], -item["credit"], item["grade"], item["semester"], item["subject"]))[:12]
    if not selected:
        return [], None, None, warnings
    credit_sum = sum(item["credit"] for item in selected)
    avg_point_100 = sum(item["point_100_scale"] * item["credit"] for item in selected) / credit_sum
    avg_grade = sum(item["converted_grade"] * item["credit"] for item in selected) / credit_sum
    return selected, _round2(avg_point_100 * 4.0), _round6(avg_grade), warnings


def _include_semester(item: Any, attendance: Dict[str, Any]) -> bool:
    if attendance.get("include_all_semesters"):
        return True
    return (int(getattr(item, "grade", 0) or 0), int(getattr(item, "semester", 0) or 0)) <= (3, 1)


def _group(item: Any, normalize_category: Callable[[str], str]) -> str:
    raw = str(getattr(item, "category", "") or "")
    subject = str(getattr(item, "subject", "") or "")
    if raw.strip() == "한국사" or subject.strip() == "한국사":
        return "한국사"
    normalized = normalize_category(raw)
    if normalized == "사회":
        return "사회"
    return normalized if normalized in ALLOWED_GROUPS else "기타"


def _practical_score(attendance: Dict[str, Any]) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return _round2(min(600.0, max(0.0, float(attendance["practical_score"]))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        values = list(scores.values())[:2]
        return _round2(min(600.0, max(0.0, sum(float(value or 0) for value in values) * 3.0)))
    if isinstance(scores, list):
        return _round2(min(600.0, max(0.0, sum(float(value or 0) for value in scores[:2]) * 3.0)))
    return 600.0


def _school_violence_deduction(attendance: Dict[str, Any]) -> float:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", []))
    if not isinstance(raw, list):
        raw = [raw]
    measures = [int(float(value)) for value in raw if value not in (None, "")]
    deduction_100 = sum(VIOLENCE_DEDUCTION_100_SCALE.get(measure, 0.0) for measure in measures)
    return _round2(deduction_100 * 10.0)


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
        "입학처 공식 다운로드 https://enter.anyang.ac.kr/files/enter/menu/202606/b81471f3a7582c4b167e098584e43bd6.pdf 와 active PDF SHA 일치",
        "p.16: 실기/실적 실기우수자 스포츠과학과 22명, 수능최저 없음, 학생부 교과 40점 + 실기평가 60점, 총점 100점",
        "p.17-p.18: 스포츠과학과 실기평가 제자리멀리뛰기(cm), 배근력(kg), 각 2회 시행 후 상위 기록 반영",
        "p.18: 실기 배점은 두 종목 각각 100점 배점표이며 DB 1,000점 스케일에서는 두 종목 합계 x 3으로 600점 만점 반영",
        "p.27: 실기/실적 예체능계열은 국어/수학/영어/사회 교과 중 상위 12과목, 한국사 포함, 3학년 1학기까지, 진로선택 성취도 제외",
        "p.27: 석차등급 반영점수는 1등급 100, 2등급 95, 3등급 90, 4등급 85, 5등급 80, 6등급 65, 7등급 50, 8등급 30, 9등급 0",
        "p.28: 체육특기자/경기실적우수자 출결 반영은 스포츠과학과 실기우수자에는 별도 반영하지 않음",
        "p.28: 전 전형 학교폭력 조치사항은 1~3호 0점, 4~5호 3점, 6~7호 5점, 8~9호 10점 감점이며 복수 조치는 합산",
    ]
