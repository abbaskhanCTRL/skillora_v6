import re
import os
import shutil
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from app.ml.taxonomy import compile_skill_pattern, taxonomy_service


class ExtractionError(RuntimeError):
    """Raised cleanly when resume text extraction or optional OCR fails."""

SECTION_PATTERNS = {
    "experience": re.compile(r"\b(work\s+experience|experience|employment\s+history|professional\s+experience|work\s+history)\b", re.I),
    "projects": re.compile(r"\b(projects|technical\s+projects|personal\s+projects|academic\s+projects)\b", re.I),
    "skills": re.compile(r"\b(skills|technical\s+skills|core\s+competencies|technologies|tools\s+&\s+technologies|tech\s+stack)\b", re.I),
    "education": re.compile(r"\b(education|academic\s+background|degrees|qualification)\b", re.I),
    "certifications": re.compile(r"\b(certifications|certificates|licenses|courses)\b", re.I),
}

KNOWN_SECTION_HEADINGS = {
    "EDUCATION", "SUMMARY", "EXPERIENCE", "PROJECTS", "SKILLS",
    "TECHNICALSKILLS", "WORKHISTORY", "CERTIFICATIONS", "PROFILE",
    "OBJECTIVE", "PUBLICATIONS", "AWARDS", "LANGUAGES", "INTERESTS",
    "REFERENCES", "EMPLOYMENTHISTORY", "ACADEMICBACKGROUND", "CORECOMPETENCIES"
}

def _ocr_pdf_pages(doc: Any) -> str:
    """Attempt optional OCR extraction on scanned PDF pages with explicit errors."""
    try:
        import pytesseract  # type: ignore[import-not-found]
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ExtractionError(
            "Uploaded PDF has no selectable text and optional OCR dependencies "
            "(pytesseract, Pillow) are not installed. Upload a text-based PDF, DOCX, TXT, or paste text."
        ) from exc

    if not shutil.which("tesseract"):
        raise ExtractionError(
            "Uploaded PDF has no selectable text and the system Tesseract OCR binary was not found on PATH."
        )

    ocr_pages: List[str] = []
    try:
        for page in doc:
            pix = page.get_pixmap(dpi=200)
            mode = "RGBA" if pix.alpha else "RGB"
            img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
            text = pytesseract.image_to_string(img)
            if text and text.strip():
                ocr_pages.append(text.strip())
    except Exception as exc:
        raise ExtractionError(f"OCR extraction failed on scanned PDF: {exc}") from exc

    return "\n".join(ocr_pages).strip()


def extract_text_from_file(file_path: str) -> Tuple[str, float]:
    """
    Extracts text from PDF, DOCX, or TXT/MD file.
    Returns (raw_text, extraction_quality) or raises ExtractionError on failure.
    """
    if not os.path.exists(file_path):
        raise ExtractionError(f"Resume file not found: {os.path.basename(file_path)}")

    ext = os.path.splitext(file_path)[1].lower()
    raw_text = ""
    quality = 1.0

    if ext == ".pdf":
        try:
            import fitz  # PyMuPDF
        except ImportError as exc:
            raise ExtractionError(
                "PDF extraction requires pymupdf (fitz), which is not installed."
            ) from exc

        try:
            doc = fitz.open(file_path)
        except Exception as exc:
            raise ExtractionError(
                f"Unable to read PDF '{os.path.basename(file_path)}': {exc}"
            ) from exc

        try:
            pages = [page.get_text() for page in doc]
            raw_text = "\n".join(pages).strip()
            if not raw_text:
                raw_text = _ocr_pdf_pages(doc)
                quality = 0.7 if raw_text else 0.0
            elif len(raw_text) < 100:
                quality = 0.5
        finally:
            doc.close()

        if not raw_text:
            raise ExtractionError("No readable text could be extracted from the uploaded PDF.")

    elif ext == ".docx":
        try:
            import docx
        except ImportError as exc:
            raise ExtractionError(
                "DOCX extraction requires python-docx, which is not installed."
            ) from exc

        try:
            doc = docx.Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            raw_text = "\n".join(paragraphs).strip()
        except Exception as exc:
            raise ExtractionError(
                f"Unable to read DOCX '{os.path.basename(file_path)}': {exc}"
            ) from exc

        if not raw_text:
            raise ExtractionError("No readable text could be extracted from the uploaded DOCX.")

    elif ext in [".txt", ".md"]:
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                raw_text = f.read().strip()
        except Exception as exc:
            raise ExtractionError(
                f"Unable to read text file '{os.path.basename(file_path)}': {exc}"
            ) from exc

        if not raw_text:
            raise ExtractionError("Uploaded resume text file is empty.")
    else:
        raise ExtractionError(
            f"Unsupported resume file format '{ext or 'none'}'. Supported formats: .pdf, .docx, .txt, .md."
        )

    return raw_text, quality

def split_resume_sections(text: str) -> Dict[str, str]:
    """Segments resume text into standard sections."""
    lines = text.split("\n")
    sections: Dict[str, List[str]] = {
        "summary": [],
        "experience": [],
        "projects": [],
        "skills": [],
        "education": [],
        "certifications": [],
    }

    current_section = "summary"

    for line in lines:
        cleaned_line = line.strip()
        if not cleaned_line:
            continue

        # Handle spaced-out headings like E D U C A T I O N -> EDUCATION
        despaced_line = re.sub(r"(\b[A-Za-z])\s+(?=[A-Za-z]\b)", r"\1", cleaned_line)

        matched_section = None
        for sec, pat in SECTION_PATTERNS.items():
            if (pat.search(cleaned_line) or pat.search(despaced_line)) and len(cleaned_line) < 45:
                matched_section = sec
                break

        if matched_section:
            current_section = matched_section
        else:
            sections[current_section].append(cleaned_line)

    return {k: "\n".join(v) for k, v in sections.items() if v}

def extract_skills_with_evidence(
    raw_text: str,
    sections: Optional[Dict[str, str]] = None
) -> List[Dict[str, Any]]:
    """
    Extracts canonical skills with exact sentence evidence and character offsets.
    Does NOT fabricate skills.
    """
    if sections is None:
        sections = split_resume_sections(raw_text)

    found_skills: Dict[str, Dict[str, Any]] = {}
    lower_text = raw_text.lower()

    # Search across known taxonomy skills & aliases
    for canonical_id, item in taxonomy_service.skills.items():
        name = item["name"]
        terms_to_check = [name.lower()] + [a.lower() for a in item.get("aliases", [])]

        for term in terms_to_check:
            term_clean = term.strip()
            if not term_clean or term_clean not in lower_text:
                continue

            # Boundary-safe regex search supporting C++, C#, .NET without false substrings
            pattern = compile_skill_pattern(term_clean)

            for match in pattern.finditer(raw_text):
                span_start, span_end = match.start(), match.end()

                # Guard 1: Single letter terms like 'c' or 'r' must NOT match inside spaced-out words (e.g. E D U C A T I O N)
                if len(term_clean) == 1:
                    surrounding = raw_text[max(0, span_start - 3):min(len(raw_text), span_end + 3)]
                    if re.search(r"[A-Za-z]\s+[A-Za-z]|[A-Za-z]\s*,\s*[A-Za-z]", surrounding):
                        # If adjacent single letters with spaces, e.g. 'E D U C A', skip
                        if re.search(rf"[A-Za-z]\s+{re.escape(term_clean)}|{re.escape(term_clean)}\s+[A-Za-z]", surrounding, re.I):
                            continue
                    # Single letter 'c' must be uppercase 'C' in technical context (e.g. C++, C/, C language, or after programming/languages)
                    if term_clean == "c":
                        matched_str = raw_text[span_start:span_end]
                        if matched_str != "C":
                            continue
                        # Ensure technical context
                        line_start = max(0, raw_text.rfind("\n", 0, span_start) + 1)
                        line_end = raw_text.find("\n", span_end)
                        if line_end == -1:
                            line_end = len(raw_text)
                        line_text = raw_text[line_start:line_end].lower()
                        if not any(k in line_text for k in ["programming", "language", "c++", "c#", "python", "java", "tech", "skills"]):
                            continue
                    elif term_clean == "r":
                        matched_str = raw_text[span_start:span_end]
                        if matched_str != "R":
                            continue
                        line_start = max(0, raw_text.rfind("\n", 0, span_start) + 1)
                        line_end = raw_text.find("\n", span_end)
                        if line_end == -1:
                            line_end = len(raw_text)
                        line_text = raw_text[line_start:line_end].lower()
                        if not any(k in line_text for k in ["programming", "language", "r studio", "r-lang", "python", "statistics", "data analysis"]):
                            continue

                # Find containing sentence/line
                sent_start = max(0, raw_text.rfind("\n", 0, span_start) + 1)
                sent_end = raw_text.find("\n", span_end)
                if sent_end == -1:
                    sent_end = len(raw_text)
                sentence = raw_text[sent_start:sent_end].strip()

                # Guard 2: Skip if the sentence itself is just a known section heading
                compact_sentence = re.sub(r"[^A-Za-z0-9]", "", sentence.upper())
                if compact_sentence in KNOWN_SECTION_HEADINGS or (len(compact_sentence) < 40 and any(h in compact_sentence for h in ["EDUCATION", "SUMMARY", "WORKEXPERIENCE"])):
                    continue

                # Determine section
                section_found = "skills"
                for sec_name, sec_text in sections.items():
                    if pattern.search(sec_text):
                        section_found = sec_name
                        break

                # Confidence based on section
                weight_map = {
                    "experience": 1.0,
                    "projects": 0.95,
                    "skills": 0.90,
                    "education": 0.80,
                    "summary": 0.85,
                }
                conf = weight_map.get(section_found, 0.85)

                if canonical_id not in found_skills or conf > found_skills[canonical_id]["confidence"]:
                    found_skills[canonical_id] = {
                        "skill_name": name,
                        "canonical_id": canonical_id,
                        "section": section_found,
                        "sentence_text": sentence[:200],
                        "span_start": span_start,
                        "span_end": span_end,
                        "extraction_method": "exact" if term_clean == name.lower() else "alias",
                        "confidence": conf,
                        "explicit": True,
                        "review_status": "confirmed",
                        "self_proficiency": 75.0,  # Default reasonable self-rating
                    }
            if canonical_id in found_skills and found_skills[canonical_id]["confidence"] >= 1.0:
                break

    return list(found_skills.values())


def estimate_candidate_years(
    raw_text: str,
    sections: Optional[Dict[str, str]] = None,
) -> Optional[float]:
    """
    Deterministically extracts total years of experience from resume date spans or explicit statements.
    Merges overlapping intervals to prevent double-counting and properly resolves 'Present/Current'.
    Returns None when no verifiable duration evidence is present (never fabricates 2.0 years).
    """
    if not raw_text or not raw_text.strip():
        return None
    if sections is None:
        sections = split_resume_sections(raw_text)

    exp_text = sections.get("experience", "") or raw_text
    current_year = datetime.now(timezone.utc).year

    # 1. Explicit statement (e.g. "5 years of experience")
    explicit_match = re.search(r"\b(\d{1,2})\+?\s+years?\s+(?:of\s+)?experience\b", exp_text, re.I)
    if explicit_match:
        val = float(explicit_match.group(1))
        if 0.0 <= val <= 45.0:
            return val

    # 2. Extract explicit date intervals (e.g. "2018 - 2022", "2021 to Present")
    range_pattern = re.compile(
        r"\b(19\d\d|20\d\d)\s*(?:[-–—]|to)\s*(19\d\d|20\d\d|present|current|now)\b",
        re.I,
    )
    intervals: List[Tuple[int, int]] = []
    for match in range_pattern.finditer(exp_text):
        start_yr = int(match.group(1))
        end_str = match.group(2).lower()
        end_yr = current_year if end_str in ("present", "current", "now") else int(end_str)
        if 1960 <= start_yr <= current_year and start_yr <= end_yr <= current_year + 1:
            intervals.append((start_yr, end_yr))

    if intervals:
        # Merge overlapping intervals to prevent double-counting of simultaneous roles
        intervals.sort(key=lambda x: x[0])
        merged = [intervals[0]]
        for start, end in intervals[1:]:
            prev_start, prev_end = merged[-1]
            if start <= prev_end:
                merged[-1] = (prev_start, max(prev_end, end))
            else:
                merged.append((start, end))
        total_span = sum(end - start for start, end in merged)
        return min(45.0, max(0.5, float(total_span)))

    # 3. Fallback: span between min and max year mentioned
    year_matches = re.findall(r"\b(20\d\d|19\d\d)\b", exp_text)
    if len(year_matches) >= 2:
        yrs = [int(y) for y in year_matches if 1960 <= int(y) <= current_year + 1]
        if len(yrs) >= 2:
            span = max(yrs) - min(yrs)
            if span >= 0:
                return min(40.0, float(span))

    return None



