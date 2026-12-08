"""Clinical Trial and Discovery Batch — what Literature Discovery collects.

A Clinical Trial is Data about research in progress, not Evidence (see GLOSSARY). A
Discovery Batch is the dated record of one Literature Discovery. Both hold English source
text only; Spanish Translations live beside them, never inside them.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from .paper import Paper


class ClinicalTrial(BaseModel):
    """A registered clinical study (ClinicalTrials.gov), identified by its NCT number."""

    nct_id: str
    title: str = ""
    official_title: str = ""
    status: str = ""  # registry value, e.g. RECRUITING, NOT_YET_RECRUITING
    phases: List[str] = Field(default_factory=list)  # e.g. PHASE2, NA
    study_type: str = ""  # INTERVENTIONAL / OBSERVATIONAL
    conditions: List[str] = Field(default_factory=list)
    interventions: List[str] = Field(default_factory=list)
    enrollment: Optional[int] = None
    sponsor: str = ""
    countries: List[str] = Field(default_factory=list)
    start_date: str = ""
    primary_completion_date: str = ""
    first_posted: str = ""
    last_updated: str = ""
    brief_summary: str = ""
    topics: List[str] = Field(default_factory=list)  # clinical areas that found it
    has_results: bool = False  # results posted on the registry (it may become Evidence)
    results_first_posted: str = ""

    @property
    def url(self) -> str:
        return f"https://clinicaltrials.gov/study/{self.nct_id}"


class DiscoveryBatch(BaseModel):
    """The record of one Literature Discovery: window, queries, candidates and errors."""

    batch_id: str  # DISC-YYYY-MM
    month: str  # YYYY-MM
    generated: str = ""  # ISO timestamp
    window_start: str = ""  # YYYY-MM-DD (PubMed entry date / trial first-posted)
    window_end: str = ""
    sources: List[str] = Field(default_factory=list)
    queries: Dict[str, dict] = Field(default_factory=dict)  # area -> Topic Query used
    papers: List[Paper] = Field(default_factory=list)  # Candidate Papers (status: discovered)
    trials: List[ClinicalTrial] = Field(default_factory=list)
    already_known: List[str] = Field(default_factory=list)  # PMIDs/DOIs skipped as known
    errors: List[str] = Field(default_factory=list)  # per-source failures (run continues)
