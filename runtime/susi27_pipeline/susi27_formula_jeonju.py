from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord, normalize_category, non_calculation_result


UNIVERSITY = "전주대학교"
PDF_PATH = "source_files/pdfs_official/전주대학교/2027_전주대학교_수시모집요강.pdf"
FORMULA_KEY = "JJU_2027_OFFICIAL_TOP3GROUP_CREDITWEIGHTED_TO_3_1"
PRACTICAL_KEY = f"{FORMULA_KEY}_PRACTICAL30_70_CAREER_NA"
COURSE_KEY = f"{FORMULA_KEY}_COURSE100_CAREER_BONUS"


def _round(value: float, places: str = "0.001") -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ""):
            return default
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    return int(_to_float(value, float(default)))


def _flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "y", "yes", "o", "on"}


def _before_3_1(subject: SubjectRecord) -> bool:
    return (_to_int(subject.grade), _to_int(subject.semester)) <= (3, 1)


def _group(subject: SubjectRecord) -> str:
    raw = str(subject.category or "")
    if "한국사" in raw or "역사" in raw or "도덕" in raw:
        return "사회"
    return normalize_category(raw)


def _regular_rows(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        group = _group(subject)
        grade = _to_int(subject.rank_grade, -1)
        if not _before_3_1(subject) or group not in {"국어", "영어", "수학", "사회", "과학"} or not 1 <= grade <= 9:
            continue
        rows.append({
            "index": index,
            "grade": subject.grade,
            "semester": subject.semester,
            "category": group,
            "subject": subject.subject,
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": grade,
            "point": grade,
        })
    return rows


def _select_regular(transcript: List[SubjectRecord]) -> List[Dict[str, Any]]:
    rows = _regular_rows(transcript)
    groups: List[Tuple[float, str, List[Dict[str, Any]]]] = []
    for group in ["국어", "영어", "수학", "사회", "과학"]:
        group_rows = [row for row in rows if row["category"] == group]
        credit_sum = sum(float(row["credit"] or 0) for row in group_rows)
        if credit_sum >= 10:
            avg = sum(float(row["converted_grade"]) * float(row["credit"] or 0) for row in group_rows) / credit_sum
            groups.append((avg, group, group_rows))
    if len(groups) >= 3:
        selected: List[Dict[str, Any]] = []
        for _, _, group_rows in sorted(groups, key=lambda item: (item[0], item[1]))[:3]:
            selected.extend(group_rows)
        return selected
    return rows


def _weighted_average_grade(selected: List[Dict[str, Any]]) -> float:
    credit_sum = sum(float(row["credit"] or 0) for row in selected)
    if credit_sum <= 0:
        return 9.0
    return sum(float(row["converted_grade"]) * float(row["credit"] or 0) for row in selected) / credit_sum


def _career_bonus(transcript: List[SubjectRecord]) -> float:
    points = {"A": 6.0, "B": 4.0, "C": 2.0}
    rows: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        group = _group(subject)
        achievement = str(subject.achievement or "").strip().upper()
        if not _before_3_1(subject) or achievement not in points:
            continue
        rows.append({
            "index": index,
            "grade": subject.grade,
            "semester": subject.semester,
            "category": group,
            "subject": subject.subject,
            "credit": _to_float(subject.credit, 1.0),
            "converted_grade": None,
            "point": points[achievement],
            "achievement": achievement,
        })
    selected = sorted(rows, key=lambda row: (-float(row["point"]), -float(row["credit"]), row["index"]))[:3]
    credit_sum = sum(float(row["credit"] or 0) for row in selected)
    if credit_sum <= 0:
        return 0.0
    return _round(sum(float(row["point"]) * float(row["credit"] or 0) for row in selected) / credit_sum, "0.01")


def _school_record_bonus(transcript: List[SubjectRecord]) -> float:
    bonus = 0.0
    for grade, semester in [(2, 1), (2, 2), (3, 1)]:
        credit_sum = 0.0
        for subject in transcript:
            if (_to_int(subject.grade), _to_int(subject.semester)) != (grade, semester):
                continue
            if _group(subject) in {"국어", "영어", "수학"}:
                credit_sum += _to_float(subject.credit, 0.0)
        if credit_sum >= 10:
            bonus += 10.0
    return bonus


def _violence(attendance: Dict[str, Any]) -> Tuple[float, bool]:
    raw = attendance.get("school_violence_measures", attendance.get("school_violence_measure", ""))
    values = raw if isinstance(raw, list) else str(raw).split(",")
    measures = [_to_int(value) for value in values if _to_int(value) > 0]
    if not measures:
        return 0.0, False
    measure = max(measures)
    if measure >= 8:
        return 0.0, True
    if measure >= 6:
        return 150.0, False
    if measure >= 4:
        return 120.0, False
    return 90.0, False


def _practical_score(attendance: Dict[str, Any]) -> float:
    if "practical_score" in attendance:
        score = _to_float(attendance.get("practical_score"), 700.0)
        if score <= 100:
            return 490.0 + 210.0 * (max(0.0, min(100.0, score)) / 100.0)
        return max(0.0, min(700.0, score))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, list) and scores:
        weights = [0.4, 0.3, 0.3]
        weighted = sum(max(0.0, min(100.0, _to_float(score))) * weights[index] for index, score in enumerate(scores[:3]))
        return 490.0 + 210.0 * (weighted / 100.0)
    return 700.0


def calc_jeonju_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    track = row.get("admission_track", "")
    department = row.get("department", "")
    if track == "종합일반":
        return non_calculation_result(row, UNIVERSITY, FORMULA_KEY, [f"공식 최종 수시모집요강 확인: {PDF_PATH}", "학생부종합 정성평가 전형"], "non_calculation_track")

    selected = _select_regular(transcript)
    if not selected:
        return FormulaResult("missing_selected_subjects", UNIVERSITY, department, track, None, None, None, None, None, [], FORMULA_KEY, [f"공식 최종 수시모집요강 확인: {PDF_PATH}"], ["반영 가능한 석차등급 과목 없음"])
    avg = _weighted_average_grade(selected)
    violence_deduction, violence_ineligible = _violence(attendance)
    if violence_ineligible:
        return FormulaResult("school_violence_ineligible", UNIVERSITY, department, track, None, None, None, None, _round(avg), selected, FORMULA_KEY, [f"공식 최종 수시모집요강 확인: {PDF_PATH}", "학교폭력 8~9호는 부적격 처리"], ["학교폭력 조치사항 8~9호 부적격"])

    if track == "실기일반":
        record = 210.0 + 90.0 * ((10.0 - avg) / 9.0)
        if _flag(attendance.get("practical_absent")) or _flag(attendance.get("practical_event_absent")):
            return FormulaResult("practical_absent_ineligible", UNIVERSITY, department, track, _round(record), 300.0, 700.0, None, _round(avg), selected, PRACTICAL_KEY, [f"공식 최종 수시모집요강 확인: {PDF_PATH}", "p.35/p.79: 실기고사 미응시자는 최종 불합격"], ["실기고사 미응시자는 불합격"])
        practical = _practical_score(attendance)
        total = max(0.0, record + practical - violence_deduction)
        selected_summary = selected + [
            {"category": "환산", "subject": "학생부300 + 실기700", "point": _round(record + practical)},
        ]
        return FormulaResult("ready", UNIVERSITY, department, track, _round(record), 300.0, 700.0, _round(total), _round(avg), selected_summary, PRACTICAL_KEY, _evidence_practical(), _warnings(violence_deduction))

    record = 700.0 + 300.0 * ((10.0 - avg) / 9.0)
    career = _career_bonus(transcript)
    school_bonus = _school_record_bonus(transcript) if track == "지역인재1" else 0.0
    total = max(0.0, record + career + school_bonus - violence_deduction)
    selected_summary = selected + [
        {"category": "진로", "subject": "진로선택 상위 3과목 가산점", "point": career},
        {"category": "환산", "subject": "학생부교과 1000점 + 전형별 가산점", "point": _round(record + career + school_bonus)},
    ]
    if school_bonus:
        selected_summary.append({"category": "환산", "subject": "지역인재1 학교생활기록부 가산점", "point": school_bonus})
    return FormulaResult("ready", UNIVERSITY, department, track, _round(total), 1000.0 + 6.0 + (30.0 if track == "지역인재1" else 0.0), 0.0, _round(total), _round(avg), selected_summary, COURSE_KEY, _evidence_course(), _warnings(violence_deduction))


def _warnings(violence_deduction: float) -> List[str]:
    return [f"학교폭력 조치사항 감점 {violence_deduction:g}점 반영"] if violence_deduction else []


def _evidence_practical() -> List[str]:
    return [
        f"전주대학교 2027 수시모집요강 공식 입학처 PDF: {PDF_PATH}",
        "p.76: 실기/실적 일반학생 체육학과 학생부교과30% + 실기70%, 전형총점 1,000점, 수능최저 없음",
        "p.76/p.89~90: 국영수사회(한국사 포함)과학 중 이수단위 10단위 이상 성적 상위 3개 교과군, 3-1까지",
        "p.89: 실기/실적 일반학생전형 학생부 300점 = 210 + 90×(10-평균등급)/9",
        "p.78~80: 체육학과 실기 왕복달리기 40%, 제자리멀리뛰기 30%, 메디신볼 30%",
    ]


def _evidence_course() -> List[str]:
    return [
        f"전주대학교 2027 수시모집요강 공식 입학처 PDF: {PDF_PATH}",
        "p.58/p.62: 학생부교과 일반학생·지역인재1 학생부교과100%, 전형총점 1,000점, 수능최저 없음",
        "p.86~87: 국영수사회(한국사 포함)과학 중 이수단위 10단위 이상 성적 상위 3개 교과군, 3-1까지",
        "p.87: 학생부교과 1000점 = 700 + 300×(10-평균등급)/9 + 진로선택 가산점",
        "p.87: 진로선택 상위 3과목 A=6/B=4/C=2, 학생부교과 달란트 제외 전체 적용",
    ]
