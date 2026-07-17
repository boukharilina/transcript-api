# Turns raw transcript text into structured fields, using regex instead of
# an LLM or NER model. Transcripts are semi-structured enough (labelled
# fields + a fairly consistent table) that regex handles them fine, and it
# has the property we actually want here: every match traces back to the
# exact text that produced it, and if nothing matches it just says so
# instead of guessing a plausible-looking wrong GPA.
#
# If layouts start varying too much between institutions, regex rules
# stop scaling -- at that point it's worth keeping regex for the simple
# labelled fields and adding an LLM just for the subject table, with its
# output still validated against the same schema.
import re
from dataclasses import dataclass, field

from app.models.schemas import StudentInfo, Subject, ExtractionWarning

# --- Field patterns ---------------------------------------------------------

_LABELLED = {
    "name": re.compile(r"(?:Student\s+Name|Name)\s*[:\-]\s*(.+)", re.IGNORECASE),
    "student_id": re.compile(
        r"(?:Student\s*ID|Student\s*Number|ID\s*No\.?)\s*[:\-]\s*([A-Za-z0-9\-]+)",
        re.IGNORECASE,
    ),
    "university": re.compile(
        r"(?:University|Institution|College)\s*[:\-]\s*(.+)", re.IGNORECASE
    ),
    "program": re.compile(
        r"(?:Program|Major|Degree)\s*[:\-]\s*(.+)", re.IGNORECASE
    ),
}

_GPA_RE = re.compile(
    r"(?:Cumulative\s+GPA|Overall\s+GPA|GPA|Grade\s+Point\s+Average)\s*[:\-]?\s*"
    r"(\d\.\d{1,2})",
    re.IGNORECASE,
)

_SEMESTER_RE = re.compile(
    r"^\s*(Fall|Spring|Summer|Winter)\s+\d{4}\s*$|^\s*Semester\s+\d+\s*$|"
    r"^\s*Year\s+\d\s*[-–]?\s*(Fall|Spring|Summer|Winter)?\s*\d{0,4}\s*$",
    re.IGNORECASE,
)

_GRADE_RE = re.compile(r"^[A-F][+-]?$|^(?:P|F|W|I|CR|NC|PASS|FAIL)$", re.IGNORECASE)
_CREDITS_RE = re.compile(r"^\d{1,2}(\.\d{1,2})?$")
_CODE_RE = re.compile(r"^[A-Z]{2,6}[\s-]?\d{2,4}[A-Z]?$")


def _split_columns(line: str) -> list[str]:
    # PDF/OCR text keeps table columns aligned with runs of spaces or tabs,
    # so splitting on 2+ spaces gets us back the individual columns
    return [t.strip() for t in re.split(r"\s{2,}|\t", line.strip()) if t.strip()]


@dataclass
class ExtractedTranscript:
    student: StudentInfo
    gpa: float | None
    subjects: list[Subject]
    warnings: list[ExtractionWarning] = field(default_factory=list)


class InformationExtractor:
    def extract(self, text: str) -> ExtractedTranscript:
        lines = [ln for ln in text.splitlines()]

        student = self._extract_student(text)
        gpa = self._extract_gpa(text)
        subjects = self._extract_subjects(lines)

        warnings: list[ExtractionWarning] = []
        if gpa is None:
            warnings.append(
                ExtractionWarning(field="gpa", message="GPA not found in document.")
            )
        if not student.name:
            warnings.append(
                ExtractionWarning(
                    field="student.name", message="Student name not found."
                )
            )
        if not subjects:
            warnings.append(
                ExtractionWarning(
                    field="subjects",
                    message="No subject/grade rows could be parsed.",
                )
            )

        return ExtractedTranscript(
            student=student, gpa=gpa, subjects=subjects, warnings=warnings
        )

    # -- individual field extractors ----------------------------------

    def _extract_student(self, text: str) -> StudentInfo:
        values: dict[str, str | None] = {}
        for field_name, pattern in _LABELLED.items():
            match = pattern.search(text)
            values[field_name] = match.group(1).strip() if match else None
        return StudentInfo(
            name=values["name"],
            student_id=values["student_id"],
            university=values["university"],
            program=values["program"],
        )

    def _extract_gpa(self, text: str) -> float | None:
        match = _GPA_RE.search(text)
        if not match:
            return None
        value = float(match.group(1))
        # reject anything outside a sane GPA range instead of trusting a bad match
        return value if 0.0 <= value <= 4.3 else None

    def _extract_subjects(self, lines: list[str]) -> list[Subject]:
        subjects: list[Subject] = []
        current_semester: str | None = None

        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue

            semester_match = _SEMESTER_RE.match(line)
            if semester_match:
                current_semester = line
                continue

            columns = _split_columns(line)
            subject = self._parse_row(columns, current_semester)
            if subject:
                subjects.append(subject)

        return subjects

    def _parse_row(
        self, columns: list[str], semester: str | None
    ) -> Subject | None:
        if len(columns) < 2:
            return None

        credits = None
        grade = None
        name_tokens = list(columns)

        # Credits: rightmost column matching a plausible credit value.
        if _CREDITS_RE.match(columns[-1]):
            credits = float(columns[-1])
            name_tokens = name_tokens[:-1]

        # Grade: now-rightmost column matching a grade token.
        if name_tokens and _GRADE_RE.match(name_tokens[-1]):
            grade = name_tokens[-1].upper()
            name_tokens = name_tokens[:-1]

        if not name_tokens:
            return None

        # leave a leading course code in the name, e.g. "MATH101 Calculus I" --
        # reads better than stripping it out
        name = " ".join(name_tokens).strip(" -:")

        # need at least a grade or credits to call this a course row, otherwise
        # random header/footer lines with 2+ columns get mistaken for one
        if grade is None and credits is None:
            return None
        if len(name) < 2:
            return None

        return Subject(name=name, grade=grade, credits=credits, semester=semester)
