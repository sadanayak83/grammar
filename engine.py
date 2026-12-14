"""Local grammar checking, contextual rules, edit classification and safe assembly.

LanguageTool provides linguistic candidates; this module owns the classroom
application's segmentation, taxonomy, correction policy, conflict resolution and
character-span bookkeeping. No text is sent to a public grammar service.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
import re
from typing import Callable
from urllib.parse import urlsplit

import requests


class EngineUnavailable(RuntimeError):
    """The configured local LanguageTool service could not complete a check."""


@dataclass(frozen=True)
class Edit:
    start: int
    end: int
    replacement: str
    category: str
    explanation: str
    rule_id: str
    issue_type: str = "grammar"
    source: str = "LanguageTool"


ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "prof", "sr", "jr", "vs", "etc", "e.g", "i.e", "fig", "no", "st"}


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Deterministic sentence boundaries without discarding paragraph spacing.

    Protect common abbreviations, initials and decimal points. This is a small
    classroom tokenizer, not a complete quotation/dialogue parser. Returned spans
    exclude outer whitespace, which is retained untouched during reassembly.
    """
    boundaries = []
    start = 0
    for match in re.finditer(r"[.!?]+[\"'\u201d\u2019)]*(?=\s|$)|\n+", text):
        punctuation = match.group()
        if punctuation.startswith("."):
            prefix = text[:match.start()]
            word_match = re.search(r"([\w.]+)$", prefix)
            word = word_match.group(1) if word_match else ""
            if word.lower() in ABBREVIATIONS or (len(word) == 1 and word.isalpha()):
                continue
        end = match.end()
        a, b = start, end
        while a < b and text[a].isspace(): a += 1
        while b > a and text[b - 1].isspace(): b -= 1
        if a < b: boundaries.append((a, b))
        start = end
    a, b = start, len(text)
    while a < b and text[a].isspace(): a += 1
    while b > a and text[b - 1].isspace(): b -= 1
    if a < b: boundaries.append((a, b))
    return boundaries


def utf16_to_codepoint(text: str, offset: int) -> int:
    """Translate LanguageTool's Java UTF-16 boundary to a Python character index."""
    if offset < 0: raise ValueError("Negative UTF-16 offset")
    consumed = 0
    for i, ch in enumerate(text):
        if consumed == offset: return i
        consumed += 2 if ord(ch) > 0xFFFF else 1
        if consumed > offset: raise ValueError("Offset splits a surrogate pair")
    if consumed == offset: return len(text)
    raise ValueError("UTF-16 offset exceeds input")


def classify(rule_id: str, message: str, original: str, replacement: str, issue_type: str, lt_category: str) -> str:
    """Application taxonomy; transparent heuristics, not gold error annotations."""
    rid = rule_id.upper()
    info = (rid + " " + message).lower()
    old, new = original.lower().strip(), replacement.lower().strip()
    agreement_pairs = ({"is", "are"}, {"was", "were"}, {"has", "have"}, {"does", "do"}, {"am", "is"}, {"am", "are"})
    if any({old, new} == pair for pair in agreement_pairs): return "Subject-verb agreement"
    if any(k in info for k in ["subject_verb", "verb_agr", "noun_verb", "prp_vbz", "non3prs", "pers_pronoun_agreement", "subject-verb", "subject–verb", "verb form for", "third-person singular"]):
        return "Subject-verb agreement"
    if any(k in info for k in ["a_vs_an", "article", "determiner", "missing_det", "a_plural"]): return "Article and determiner"
    if any(k in info for k in ["preposition", "interested_on", "discuss_about", "mention_about", "depend_of"]): return "Preposition"
    if any(k in info for k in ["tense", "perfect", "past_participle", "past participle", "past tense", "did_baseform", "verb_gerund", "after_aux"]): return "Verb tense and aspect"
    if any(k in info for k in ["pronoun", "their_there", "he_him", "she_her"]): return "Pronoun agreement"
    if any(k in info for k in ["word_order", "word order", "adverb_position"]): return "Word order"
    if any(k in info for k in ["plural", "singular", "noun_number", "noun number", "countable"]): return "Singular and plural noun"
    if issue_type == "misspelling" or lt_category.upper() == "TYPOS": return "Spelling"
    if issue_type in {"style", "register", "locale", "inconsistency"} or lt_category.upper() in {"STYLE", "REDUNDANCY", "COLLOQUIALISMS"}: return "Style and usage"
    if lt_category.upper() in {"TYPOGRAPHY", "PUNCTUATION", "CASING"} or issue_type in {"typographical", "whitespace"}: return "Punctuation and typography"
    # Some LT rules describe agreement without using a standardized rule id.
    if re.search(r"\bverb\b", info) and re.search(r"\b(singular|plural|agree)\b", info): return "Subject-verb agreement"
    return "Other grammar"


PAST = {"seen": "saw", "gone": "went", "eaten": "ate", "written": "wrote", "taken": "took", "done": "did", "bought": "bought", "met": "met", "read": "read", "visited": "visited", "finished": "finished", "completed": "completed", "watched": "watched", "played": "played", "worked": "worked"}
PERFECT_PAST = re.compile(
    r"\b(?:I|[Yy]ou|[Hh]e|[Ss]he|[Ii]t|[Ww]e|[Tt]hey)\s+"
    r"(?P<verb>(?:have|has)\s+(?P<part>" + "|".join(PAST) + r"))\b"
    r"(?P<tail>[^.!?;\n]{0,100}?)\b(?:yesterday|last (?:night|week|month|year)|in (?:19|20)\d{2}|\d+ days? ago)\b",
    re.IGNORECASE,
)


def contextual_candidates(text: str) -> list[Edit]:
    """A bounded pedagogical rule: completed past time licenses simple past.

    Present perfect is preserved with since/for and complex relative/subordinate
    clauses are skipped because a time phrase can then modify another event.
    This is intentionally limited, not a learned tense disambiguation model.
    """
    edits = []
    for m in PERFECT_PAST.finditer(text):
        if re.search(r"\b(since|for|who|which|that|because|when|although|if)\b", m.group("tail"), re.I): continue
        old = m.group("verb")
        replacement = PAST[m.group("part").lower()]
        if old[0].isupper(): replacement = replacement.capitalize()
        edits.append(Edit(m.start("verb"), m.end("verb"), replacement, "Verb tense and aspect",
            "A finished past-time expression (for example, yesterday) calls for simple past here; the perfect auxiliary is removed and the past verb form is used.",
            "CONTEXT_FINISHED_PAST", source="Application contextual rule"))
    # Preserve past tense when fixing agreement rather than accepting a first
    # engine suggestion that might switch from past to present.
    for m in re.finditer(r"\b(?:they|we|you)\s+(?P<verb>was)\b", text, re.I):
        replacement = "Were" if m.group("verb")[0].isupper() else "were"
        edits.append(Edit(m.start("verb"), m.end("verb"), replacement, "Subject-verb agreement",
            "A plural subject (or you) takes were in the past tense; the past-time meaning is retained.",
            "CONTEXT_PLURAL_PAST_AGREEMENT", source="Application contextual rule"))
    # Limit this pattern to a determiner immediately followed by one noun and
    # the finite verb; complex relative clauses are deliberately not rewritten.
    for m in re.finditer(r"\b(?:each|every)\s+(?!of\b)[A-Za-z]+\s+(?P<verb>have|are|do)\b", text, re.I):
        replacement = {"have":"has", "are":"is", "do":"does"}[m.group("verb").lower()]
        if m.group("verb")[0].isupper(): replacement=replacement.capitalize()
        edits.append(Edit(m.start("verb"),m.end("verb"),replacement,"Subject-verb agreement",
            "Each or every with a singular noun takes a singular finite verb in this construction.",
            "CONTEXT_DISTRIBUTIVE_AGREEMENT", source="Application contextual rule"))
    # A small collocation rule complements LanguageTool; temporal 'on Monday'
    # and 'on occasion' uses are excluded, because on need not be an error there.
    for m in re.finditer(r"\binterested\s+(?P<prep>on)\s+(?P<next>[A-Za-z]+)\b", text, re.I):
        if m.group("next").lower() in {"monday","tuesday","wednesday","thursday","friday","saturday","sunday","occasion","arrival","return","that","this"}: continue
        edits.append(Edit(m.start("prep"),m.end("prep"),"in","Preposition",
            "The adjective interested normally selects in when introducing its topic or activity.",
            "CONTEXT_INTERESTED_IN", source="Application contextual rule"))
    return edits


def protected_spans(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in re.finditer(r'`[^`\n]*`|"[^"\n]*"|\u201c[^\u201d\n]*\u201d|(?<!\w)\x27[^\x27\n]+\x27(?!\w)', text)]


def guarded_reason(edit: Edit, text: str) -> str | None:
    if edit.category in {"Spelling", "Style and usage", "Punctuation and typography"}:
        return "Conservative mode does not automatically apply spelling, style or formatting suggestions."
    for a, b in protected_spans(text):
        if (edit.start < b and edit.end > a) or (edit.start == edit.end and a < edit.start < b):
            return "Quoted text and inline code are preserved for review."
    old = text[edit.start:edit.end]
    if re.findall(r"\d+", old) != re.findall(r"\d+", edit.replacement):
        return "An edit changing a number needs human review."
    if re.findall(r"\b(?:not|no|never)\b", old, re.I) != re.findall(r"\b(?:not|no|never)\b", edit.replacement, re.I):
        return "An edit changing negation needs human review."
    if max(len(old.split()), len(edit.replacement.split())) > 6:
        return "Long phrase rewrites need human review."
    return None


def overlaps(a: Edit, b: Edit) -> bool:
    if a.start == a.end == b.start == b.end: return True
    if a.start == a.end: return b.start <= a.start < b.end
    if b.start == b.end: return a.start <= b.start < a.end
    return a.start < b.end and b.start < a.end


class GrammarEngine:
    def __init__(self, url: str | None = None, checker: Callable | None = None):
        self.url = (url or os.environ.get("LANGUAGETOOL_URL", "http://127.0.0.1:8081")).rstrip("/")
        parsed = urlsplit(self.url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.username is not None
            or parsed.path or parsed.query or parsed.fragment
        ):
            raise ValueError("LANGUAGETOOL_URL must be an HTTP loopback address")
        self._checker = checker

    def _check(self, text: str) -> dict:
        if self._checker is not None: return self._checker(text)
        try:
            with requests.Session() as session:
                session.trust_env = False
                response = session.post(
                    self.url + "/v2/check", data={"text": text, "language": "en-US"},
                    timeout=(2, 30), allow_redirects=False,
                )
                if response.status_code != 200:
                    raise ValueError(f"Unexpected engine HTTP status {response.status_code}")
                data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("matches"), list):
                raise ValueError("Malformed engine response")
            return data
        except (requests.RequestException, ValueError) as exc:
            raise EngineUnavailable("Local LanguageTool is unavailable. Start it using the README instructions, then retry.") from exc

    def candidates(self, text: str, data: dict) -> list[Edit]:
        edits = contextual_candidates(text)
        for match in data.get("matches", []):
            if not isinstance(match, dict): continue
            replacements = match.get("replacements", [])
            if not isinstance(replacements, list) or not replacements or not isinstance(replacements[0], dict): continue
            replacement = replacements[0].get("value")
            if not isinstance(replacement, str): continue
            try:
                start = utf16_to_codepoint(text, int(match["offset"]))
                end = utf16_to_codepoint(text, int(match["offset"]) + int(match["length"]))
                if end < start: continue
            except (KeyError, TypeError, ValueError, OverflowError): continue
            if text[start:end] == replacement: continue
            rule = match.get("rule")
            if not isinstance(rule, dict): continue
            rid = str(rule.get("id", "UNKNOWN"))
            message = str(match.get("message", "Review this grammatical construction."))
            issue_type = str(rule.get("issueType", "grammar"))
            metadata = rule.get("category")
            lt_category = str(metadata.get("id", "GRAMMAR")) if isinstance(metadata, dict) else "GRAMMAR"
            category = classify(rid, message, text[start:end], replacement, issue_type, lt_category)
            edits.append(Edit(start, end, replacement, category, message, rid, issue_type))
        return edits

    def correct(self, text: str, mode: str = "guarded") -> dict:
        if mode not in {"basic", "guarded"}: raise ValueError("Unknown correction mode")
        data = self._check(text)
        spans = sentence_spans(text)
        accepted, suppressed = [], []
        # Application context rules have priority over shorter overlapping LT edits.
        ordered = sorted(self.candidates(text, data), key=lambda e: (0 if e.source.startswith("Application") else 1, e.start, -(e.end-e.start), e.rule_id))
        for edit in ordered:
            reason = guarded_reason(edit, text) if mode == "guarded" else None
            if not any(a <= edit.start <= edit.end <= b for a,b in spans):
                reason = "Suggestion crosses a sentence boundary and is retained for review."
            if reason is None and any(overlaps(edit, previous) for previous in accepted):
                reason = "Overlapping suggestion was not applied twice."
            if reason:
                suppressed.append((edit, reason))
            else: accepted.append(edit)
        accepted.sort(key=lambda e: (e.start, e.end))

        sentence_results = []
        full_parts = []; cursor = 0
        for a,b in spans:
            original = text[a:b]
            edits = [e for e in accepted if a <= e.start <= e.end <= b]
            parts=[]; local_cursor=a; errors=[]; corrected_cursor=0
            for edit in edits:
                unchanged = text[local_cursor:edit.start]
                parts.append(unchanged); corrected_cursor += len(unchanged)
                corrected_start = corrected_cursor
                parts.append(edit.replacement); corrected_cursor += len(edit.replacement)
                errors.append({"start":edit.start-a,"end":edit.end-a,"original":text[edit.start:edit.end],
                    "replacement":edit.replacement,"category":edit.category,"explanation":edit.explanation,
                    "rule_id":edit.rule_id,"corrected_start":corrected_start,"corrected_end":corrected_cursor,
                    "source":edit.source})
                local_cursor=edit.end
            parts.append(text[local_cursor:b]); corrected="".join(parts)
            review=[]
            for edit,reason in suppressed:
                if a <= edit.start <= edit.end <= b:
                    review.append({"start":edit.start-a,"end":edit.end-a,"original":text[edit.start:edit.end],
                        "replacement":edit.replacement,"category":edit.category,"explanation":edit.explanation,
                        "rule_id":edit.rule_id,"reason":reason,"source":edit.source})
            categories = list(dict.fromkeys(e["category"] for e in errors))
            sentence_results.append({"original":original,"corrected":corrected,"start":a,"end":b,
                "error_category":", ".join(categories) if categories else "No automatic correction",
                "errors":errors,"suppressed":review})
            full_parts.extend([text[cursor:a],corrected]); cursor=b
        full_parts.append(text[cursor:])
        software = data.get("software")
        version = software.get("version", "unknown") if isinstance(software, dict) else "unknown"
        return {"original":text,"corrected":"".join(full_parts),"mode":mode,"results":sentence_results,
            "summary":{"sentences":len(spans),"applied":len(accepted),"suppressed":len(suppressed)},
            "engine":{"name":"Local LanguageTool with contextual rules and application edit policy",
                "version":version,"language":"en-US","training":"No training or fine-tuning performed",
                "offset_unit":"Unicode codepoints","meaning_preservation":"Conservative heuristics; not a semantic guarantee"}}
