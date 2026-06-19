from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category


UNIVERSITY = "순천향대학교"
PDF_PATH = "source_files/pdfs_official/순천향대학교/2027_순천향대학교_수시모집요강.pdf"
PRACTICAL_FORMULA_KEY = "SCH_2027_PRACTICAL_RECORD30_PRACTICAL70"
COURSE_EXCELLENCE_FORMULA_KEY = "SCH_2027_COURSE_EXCELLENCE_RECORD1000"
DOCUMENT_FORMULA_KEY = "SCH_2027_STUDENT_COMPREHENSIVE_DOCUMENT100_NON_CALCULATION"
NOT_IN_GUIDE_KEY = "SCH_2027_SPORTS_MEDICINE_NOT_IN_OFFICIAL_PRACTICAL_GUIDE"
ALLOWED_GROUPS = {"국어", "수학", "영어", "사회", "과학", "한국사"}
GRADE_POINTS_9 = {1: 100.0, 2: 98.0, 3: 96.0, 4: 94.0, 5: 92.0, 6: 89.0, 7: 86.0, 8: 83.0, 9: 80.0}
GRADE_POINTS_5 = {1: 100.0, 2: 95.0, 3: 90.0, 4: 85.0, 5: 80.0}
CAREER_POINTS = {"A": 100.0, "B": 96.0, "C": 92.0}


def _round(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    return int(_to_float(value, float(default)))


def _before_3_1(subject: SubjectRecord) -> bool:
    return (_to_int(subject.grade), _to_int(subject.semester)) <= (3, 1)


def _group(subject: SubjectRecord) -> str:
    raw = str(subject.category or "")
    group = normalize_category(raw)
    if group in ALLOWED_GROUPS:
        return group
    if "역사" in raw or "도덕" in raw:
        return "사회"
    return "기타"


def _regular_rows(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    for subject in transcript:
        if not _before_3_1(subject):
            continue
        group = _group(subject)
        grade = _to_int(subject.rank_grade, -1)
        point_table = _grade_point_table(subject)
        if group not in ALLOWED_GROUPS or grade not in point_table:
            continue
        selected.append({
            "grade": subject.grade,
            "semester": subject.semester,
            "category": group,
            "subject": subject.subject,
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": grade,
            "point": point_table[grade],
            "source": "rank_grade_5_scale" if _is_five_grade_scale(subject) else "rank_grade_9_scale",
        })
    return selected


def _career_rows(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    for subject in transcript:
        if not _before_3_1(subject) or _group(subject) not in ALLOWED_GROUPS:
            continue
        if _is_five_grade_scale(subject):
            continue
        achievement = str(subject.achievement or "").strip().upper()
        if achievement not in CAREER_POINTS:
            continue
        selected.append({
            "grade": subject.grade,
            "semester": subject.semester,
            "category": _group(subject),
            "subject": subject.subject,
            "credit": _to_float(subject.credit, 1.0),
            "achievement": achievement,
            "point": CAREER_POINTS[achievement],
            "source": "career_achievement_A100_B96_C92",
        })
    return selected


def _is_five_grade_scale(subject: SubjectRecord) -> bool:
    value = getattr(subject, "grade_scale", None)
    if value in (None, ""):
        value = getattr(subject, "등급체계", None)
    if value in (None, ""):
        value = getattr(subject, "석차등급제", None)
    return str(value).strip() in {"5", "5등급", "5등급제"}


def _grade_point_table(subject: SubjectRecord) -> Dict[int, float]:
    return GRADE_POINTS_5 if _is_five_grade_scale(subject) else GRADE_POINTS_9


def _weighted_average(rows: List[Dict[str, Any]]) -> float:
    credits = sum(_to_float(row.get("credit"), 0.0) for row in rows)
    if credits <= 0:
        return 0.0
    return sum(_to_float(row.get("point"), 0.0) * _to_float(row.get("credit"), 0.0) for row in rows) / credits


def _career_u_score(career_average: float | None, regular_t: float) -> float:
    if career_average is None:
        if regular_t >= 96.0:
            return 1.0
        if regular_t >= 89.0:
            return 0.5
        return 0.0
    basis = career_average
    if basis >= 98.0:
        return 1.0
    if basis >= 94.0:
        return 0.5
    return 0.0


def _course_score(
    transcript: List[SubjectRecord],
    multiplier: float,
    minimum_score: float,
) -> Tuple[float, float, List[Dict[str, Any]]]:
    regular = _regular_rows(transcript)
    if not regular:
        return 0.0, 9.0, []
    regular_t = _weighted_average(regular)
    career = _career_rows(transcript)
    career_average = _weighted_average(career) if career else None
    u_score = _career_u_score(career_average, regular_t)
    course = max(minimum_score, regular_t * multiplier + u_score * (multiplier / 10.0) - (multiplier / 10.0))
    avg_grade = sum(row["converted_grade"] * _to_float(row["credit"]) for row in regular) / sum(_to_float(row["credit"]) for row in regular)
    selected = list(regular) + career
    selected.append({
        "category": "교과",
        "subject": f"T={regular_t:g}, U={u_score:g}, multiplier={multiplier:g}",
        "credit": 0,
        "point": course,
        "source": "official_course_score_TxM_UxM10_minus_M10",
    })
    return _round(course), _round(avg_grade), selected


def _practical_score(attendance: Dict[str, Any], full_score: float) -> float:
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list):
        return min(full_score, max(0.0, sum(_to_float(score) for score in scores)))
    return full_score


def _violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get("school_violence_measures", attendance.get("school_violence_measure", ""))
    if isinstance(raw, list):
        return [_to_int(value) for value in raw if _to_int(value) > 0]
    if isinstance(raw, str) and "," in raw:
        return [_to_int(value) for value in raw.split(",") if _to_int(value) > 0]
    measure = _to_int(raw)
    return [measure] if measure > 0 else []


def _violence_deduction(attendance: Dict[str, Any]) -> float:
    table = {1: 0.5, 2: 0.5, 3: 0.5, 4: 1.0, 5: 1.0, 6: 2.0, 7: 2.0, 8: 3.0, 9: 3.0}
    measures = _violence_measures(attendance)
    if not measures:
        return 0.0
    return max(table.get(measure, 0.0) for measure in measures)


def _non_calculation(row: Dict[str, Any], formula_key: str, reason: str, evidence: List[str]) -> FormulaResult:
    return FormulaResult(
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
        formula_key,
        [f"순천향대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}"] + evidence,
        [reason],
    )


def calculate(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    source_status = str(row.get("source_status") or "")
    score_logic = row.get("score_logic_json") or ""
    if "not_in_2027_official_guide" in source_status or "not_in_2027_official_guide" in str(score_logic):
        return _non_calculation(
            row,
            NOT_IN_GUIDE_KEY,
            "공식 2027 수시모집요강상 해당 실기우수자 모집이 없어 자동 산출 금지",
            [
                "p.3 주요 변경사항: 헬스케어서비스스쿨(스포츠의학전공) 실기고사 미실시",
                "p.27 실기/실적(실기우수자전형): 스포츠과학과, 스포츠응용산업학과, 디지털애니메이션학과, 공연영상학과만 모집",
            ],
        )
    if row.get("admission_track") == "일반학생":
        return _non_calculation(
            row,
            DOCUMENT_FORMULA_KEY,
            "학생부종합 일반학생전형은 서류평가 100% 정성평가 전형",
            [
                "p.21 학생부종합(일반학생전형): 전형방법 일괄합산, 학교생활기록부 서류평가 100%",
                "p.57 학생부종합전형 서류평가 방법 참조 전형으로 자동 내신 환산 대상 아님",
            ],
        )

    if row.get("admission_track") == "교과우수자":
        course, avg_grade, selected = _course_score(transcript, 10.0, 800.0)
        if not selected:
            return _non_calculation(row, COURSE_EXCELLENCE_FORMULA_KEY, "반영 가능한 석차등급 과목 없음", ["p.52 교과 성적 산출 불가능 시 불합격 처리"])
        deduction = _violence_deduction(attendance)
        total = _round(max(0.0, course - deduction))
        if deduction:
            selected.append({"category": "학교폭력", "subject": "가장 높은 조치사항 1개 반영", "credit": 0, "point": -deduction})
        evidence = [
            f"순천향대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
            "p.14 학생부교과(교과우수자전형): 일괄합산 학교생활기록부 교과 100%",
            "p.14: 헬스케어서비스스쿨(스포츠의학전공) 수능최저 국어/수학/영어 중 우수 1개 영역 3등급 이내",
            "p.52-p.53: 학생부교과전형 교과 성적 = T × 10 + U × 1 - 1, 최고 1000 최저 800",
            "p.53: 진로선택 미선택 시 U는 T 100~96=1, 95.999~89=0.5, 88.999~80=0",
            "p.53: 2025년 이후 고등학교 입학자 석차등급 5등급제 변환점수 1=100, 2=95, 3=90, 4=85, 5=80",
            "p.52: 반영교과 국어, 수학, 영어, 사회(역사/도덕/한국사 포함), 과학; 전 학년 100%, 3학년 1학기까지",
            "p.56: 학교폭력 조치사항은 전형 총점에서 3점 이내 감점, 2개 이상이면 가장 높은 조치사항 1개 반영",
        ]
        return FormulaResult(
            "ready",
            UNIVERSITY,
            row.get("department", ""),
            row.get("admission_track", ""),
            course,
            1000.0,
            0.0,
            total,
            avg_grade,
            selected,
            COURSE_EXCELLENCE_FORMULA_KEY,
            evidence,
            [],
        )

    course, avg_grade, selected = _course_score(transcript, 3.0, 240.0)
    if not selected:
        return _non_calculation(row, PRACTICAL_FORMULA_KEY, "반영 가능한 석차등급 과목 없음", ["p.52 교과 성적 산출 불가능 시 불합격 처리"])
    practical_full = 700.0
    practical = _practical_score(attendance, practical_full)
    deduction = _violence_deduction(attendance)
    total = _round(max(0.0, course + practical - deduction))
    if deduction:
        selected.append({"category": "학교폭력", "subject": "가장 높은 조치사항 1개 반영", "credit": 0, "point": -deduction})
    evidence = [
        f"순천향대학교 2027 수시모집요강 공식 PDF: {PDF_PATH}",
        "p.27 실기우수자전형 스포츠과학과/스포츠응용산업학과: 교과 최고300 최저240, 실기 최고700 최저560, 실질반영비율 30/70",
        "p.52-p.53: 교과 성적 = T × 3 + U × 0.3 - 0.3, T는 석차등급 변환점수 가중평균, U는 진로선택과목 성적",
        "p.53: 진로선택 미선택 시 U는 T 100~96=1, 95.999~89=0.5, 88.999~80=0",
        "p.53: 2025년 이후 고등학교 입학자 석차등급 5등급제 변환점수 1=100, 2=95, 3=90, 4=85, 5=80",
        "p.52: 반영교과 국어, 수학, 영어, 사회(역사/도덕/한국사 포함), 과학; 전 학년 100%, 3학년 1학기까지",
        "p.56: 학교폭력 조치사항은 전형 총점에서 3점 이내 감점, 2개 이상이면 가장 높은 조치사항 1개 반영",
    ]
    return FormulaResult(
        "ready",
        UNIVERSITY,
        row.get("department", ""),
        row.get("admission_track", ""),
        course,
        300.0,
        practical_full,
        total,
        avg_grade,
        selected,
        PRACTICAL_FORMULA_KEY,
        evidence,
        [],
    )
