from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Tuple

from susi27_university_formula_plugins import FormulaResult, SubjectRecord


UNIVERSITY = "상명대학교"
FORMULA_KEY = "SMU_2027_OFFICIAL_SILGI_RECORD_PRACTICAL"
NON_CALCULATION_FORMULA_KEY = "SMU_2027_STUDENT_COMPREHENSIVE_NON_CALCULATION"
GRADE_POINTS = {1: 100.0, 2: 98.0, 3: 96.0, 4: 94.0, 5: 90.0, 6: 80.0, 7: 60.0, 8: 40.0, 9: 0.0}
CAREER_POINTS = {"A": 100.0, "B": 96.0, "C": 90.0}
RULES = {
    "스포츠건강관리전공": {
        "campus": "서울캠퍼스",
        "record_full": 300.0,
        "practical_full": 700.0,
        "pdf_path": "source_files/pdfs_official/상명대학교/2027_상명대학교_수시모집요강.pdf",
        "text_path": "texts/pdfs_official__상명대학교__2027_상명대학교_수시모집요강.txt",
        "pdf_sha256": "567027b54f092fb3683817005ae6f7df1e400231424c47a76c052c907449be01",
        "official_page_url": "https://admission.smu.ac.kr/_seoul/iphak/mojip.html?bbsid=seoul_mojib&ctg_cd=susi",
        "official_download_url": "https://admission.smu.ac.kr/bbs/filedown.php?bbsid=seoul_mojib&file_seq=8574",
        "events": {"제자리 멀리뛰기": 0.35, "메디신볼 던지기": 0.30, "20m 왕복달리기": 0.35},
        "evidence": [
            "서울캠퍼스 p.22-p.23: 스포츠건강관리전공 12명, 학생부교과 30%, 실기고사 70%",
            "서울캠퍼스 p.23-p.24: 제자리 멀리뛰기 35%, 메디신볼 던지기 30%, 20m 왕복달리기 35%",
        ],
    },
    "스포츠융합학부": {
        "campus": "천안캠퍼스",
        "record_full": 400.0,
        "practical_full": 600.0,
        "pdf_path": "source_files/pdfs_official/상명대학교/2027_상명대학교_천안캠퍼스_수시모집요강.pdf",
        "text_path": "texts/pdfs_official__상명대학교__2027_상명대학교_천안캠퍼스_수시모집요강.txt",
        "pdf_sha256": "f433a0a0f05223bb8f206fbffd0150507899fa1b61934e51ee7b590cc895f4aa",
        "official_page_url": "https://admission.smu.ac.kr/_cheonan/iphak/mojip.html?bbsid=chunan_mojib&ctg_cd=susi",
        "official_download_url": "https://admission.smu.ac.kr/bbs/filedown.php?bbsid=chunan_mojib&file_seq=8571",
        "events": {"50M 달리기": 1 / 3, "좌전굴": 1 / 3, "제자리 멀리뛰기": 1 / 3},
        "evidence": [
            "천안캠퍼스 p.16: 스포츠융합학부 37명, 학생부교과 40%, 실기고사 60%",
            "천안캠퍼스 p.35-p.36: 50M 달리기, 좌전굴, 제자리 멀리뛰기 각 100점 배점표",
        ],
    },
}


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


def _include_grade3_semester2(attendance: Dict[str, Any]) -> bool:
    return bool(attendance.get("is_graduate") or attendance.get("include_grade3_semester2"))


def _within_period(subject: SubjectRecord, attendance: Dict[str, Any]) -> bool:
    grade = _to_int(getattr(subject, "grade", 0))
    semester = _to_int(getattr(subject, "semester", 0))
    if grade not in {1, 2, 3} or semester not in {1, 2}:
        return False
    if grade == 3 and semester == 2 and not _include_grade3_semester2(attendance):
        return False
    return True


def _is_career(subject: SubjectRecord) -> bool:
    explicit = str(getattr(subject, "course_type", "") or getattr(subject, "교과구분", "") or "")
    if "진로" in explicit:
        return True
    return getattr(subject, "rank_grade", None) in (None, "") and str(getattr(subject, "achievement", "") or "").upper() in CAREER_POINTS


def _regular_row(subject: SubjectRecord, index: int) -> Dict[str, Any] | None:
    rank_grade = _to_int(getattr(subject, "rank_grade", None), -1)
    if 1 <= rank_grade <= 9:
        return _summary(subject, index, rank_grade, GRADE_POINTS[rank_grade], "rank_grade")
    return None


def _career_row(subject: SubjectRecord, index: int) -> Dict[str, Any] | None:
    achievement = str(getattr(subject, "achievement", "") or "").strip().upper()
    if achievement in CAREER_POINTS:
        return _summary(subject, index, achievement, CAREER_POINTS[achievement], "career_achievement")
    return None


def _summary(subject: SubjectRecord, index: int, converted: Any, point: float, source: str) -> Dict[str, Any]:
    return {
        "index": index,
        "grade": _to_int(getattr(subject, "grade", 0)),
        "semester": _to_int(getattr(subject, "semester", 0)),
        "category": str(getattr(subject, "category", "") or ""),
        "subject": str(getattr(subject, "subject", "") or ""),
        "credit": _to_float(getattr(subject, "credit", 1.0), 1.0),
        "converted_grade": converted,
        "point": point,
        "source": source,
    }


def _record_score(rule: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> Tuple[float, float | None, List[Dict[str, Any]]]:
    regular: List[Dict[str, Any]] = []
    career: List[Dict[str, Any]] = []
    for index, subject in enumerate(transcript):
        if not _within_period(subject, attendance):
            continue
        if _is_career(subject):
            row = _career_row(subject, index)
            if row:
                career.append(row)
        else:
            row = _regular_row(subject, index)
            if row:
                regular.append(row)
    career_selected = sorted(career, key=lambda row: (-_to_float(row["point"]), -_to_float(row["credit"]), row["index"]))[:3]
    selected = regular + career_selected
    credit_sum = sum(_to_float(row["credit"]) for row in selected)
    if credit_sum <= 0:
        return 0.0, None, []
    average = sum(_to_float(row["point"]) * _to_float(row["credit"]) for row in selected) / credit_sum
    score = _round(average * (_to_float(rule["record_full"]) / 100.0))
    grade_terms = [(_to_float(row["converted_grade"]), _to_float(row["credit"], 1.0)) for row in regular if isinstance(row.get("converted_grade"), int)]
    avg_grade = _round(sum(g * c for g, c in grade_terms) / sum(c for _, c in grade_terms)) if grade_terms else None
    selected.append({"category": "학생부", "subject": f"환산평균 {average:.3f} × 반영비율 {rule['record_full'] / 100:.1f}", "point": score, "source": "official_record_formula"})
    return score, avg_grade, selected


def _practical_score(rule: Dict[str, Any], attendance: Dict[str, Any]) -> float:
    full_score = _to_float(rule["practical_full"])
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return 0.0
    if attendance.get("practical_score") not in (None, ""):
        return min(full_score, max(0.0, _to_float(attendance.get("practical_score"))))
    scores = attendance.get("practical_event_scores")
    if isinstance(scores, dict):
        total = 0.0
        for name, weight in rule["events"].items():
            total += min(100.0, max(0.0, _to_float(scores.get(name, scores.get(name.replace(" ", ""), 100.0))))) * float(weight)
        return _round(total * full_score / 100.0)
    if isinstance(scores, list):
        raw_total = sum(min(100.0, max(0.0, _to_float(score))) for score in scores)
        return _round((raw_total / max(1, len(rule["events"]))) * full_score / 100.0)
    return full_score


def _violence_measures(attendance: Dict[str, Any]) -> List[int]:
    raw = attendance.get("school_violence_measures")
    if raw in (None, ""):
        raw = attendance.get("school_violence_measure", attendance.get("학교폭력조치", 0))
    if isinstance(raw, (list, tuple, set)):
        return [_to_int(value) for value in raw if _to_int(value) > 0]
    if isinstance(raw, str) and any(separator in raw for separator in [",", "/", " "]):
        tokens = raw.replace("/", ",").replace(" ", ",").split(",")
        return [_to_int(token) for token in tokens if _to_int(token) > 0]
    measure = _to_int(raw)
    return [measure] if measure > 0 else []


def _violence(attendance: Dict[str, Any]) -> float:
    deduction = 0.0
    for measure in _violence_measures(attendance):
        if measure in {5, 6, 7}:
            deduction += 5.0
        elif measure in {8, 9}:
            deduction += 10.0
    return min(10.0, deduction)


def calc_sangmyung_2027(row: Dict[str, Any], transcript: List[SubjectRecord], attendance: Dict[str, Any]) -> FormulaResult:
    department = str(row.get("department", "") or "")
    track = str(row.get("admission_track", "") or "")
    rule = RULES.get(department)
    if not rule or "실기" not in track:
        formula_key = NON_CALCULATION_FORMULA_KEY if _is_student_comprehensive(track) else FORMULA_KEY
        return FormulaResult("non_calculation_track", UNIVERSITY, department, track, None, None, None, None, None, [], formula_key, _evidence(None), ["상명대 학생부종합 정성평가 또는 공식 실기전형 산식 대상 외 row"])
    record, avg_grade, selected = _record_score(rule, transcript, attendance)
    practical = _practical_score(rule, attendance)
    if attendance.get("practical_absent") or attendance.get("practical_event_absent"):
        return FormulaResult("sangmyung_practical_absent_ineligible", UNIVERSITY, department, track, None, rule["record_full"], rule["practical_full"], None, avg_grade, selected, FORMULA_KEY, _evidence(rule), ["실기고사 미응시 또는 종목결시는 불합격"])
    deduction = _violence(attendance)
    if deduction:
        measures = ",".join(str(measure) for measure in _violence_measures(attendance))
        selected.append({"category": "학교폭력", "subject": f"전형총점 감점({measures}호)", "point": -deduction, "source": "official_school_violence"})
    total = _round(record + practical - deduction)
    return FormulaResult("ready", UNIVERSITY, department, track, record, rule["record_full"], rule["practical_full"], total, avg_grade, selected, FORMULA_KEY, _evidence(rule), [])


def _evidence(rule: Dict[str, Any] | None) -> List[str]:
    common = [
        "상명대학교 2027 수시모집요강 공식 PDF 기준",
        "학교생활기록부 교과성적: 전학년 과목별 등급 및 이수단위 반영, 졸업예정자는 3학년 1학기까지, 진로선택 우수 최대 3과목",
        "석차등급 환산점수 100/98/96/94/90/80/60/40/0, 진로선택 A=100/B=96/C=90",
        "학교폭력 실기전형: 1~4호 감점 없음, 5~7호 5점, 8~9호 10점, 누적 감점하되 최대 10점",
    ]
    if not rule:
        return common
    return [
        f"{rule['campus']} 공식 PDF: {rule['pdf_path']}",
        f"입학처 공식 PDF SHA256 {rule['pdf_sha256']}",
        f"공식 페이지: {rule['official_page_url']}",
    ] + common + list(rule["evidence"])


def _is_student_comprehensive(track: str) -> bool:
    return "상명인재" in track or "기회균형" in track
