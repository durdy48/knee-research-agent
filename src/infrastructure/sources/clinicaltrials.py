"""ClinicalTrialsGovSearcher — recruiting Clinical Trials (ClinicalTrials.gov API v2, free).

Implements the ``TrialSearcher`` port. Returns trials that are recruiting or about to
recruit, newest first, with no country filter. Registry text is kept verbatim (English);
Spanish Translations are produced separately and never stored here.
"""
from __future__ import annotations

import json
from typing import List, Optional, Sequence

from core.models import ClinicalTrial
from core.ports.services import TrialSearcher

from .http import Fetcher, http_get

API = "https://clinicaltrials.gov/api/v2/studies"
RECRUITING_STATUSES = ("RECRUITING", "NOT_YET_RECRUITING")


def parse_study(study: dict, topic: str) -> Optional[ClinicalTrial]:
    ps = study.get("protocolSection", {})
    ident = ps.get("identificationModule", {})
    nct = ident.get("nctId")
    if not nct:
        return None
    status = ps.get("statusModule", {})
    design = ps.get("designModule", {})
    arms = ps.get("armsInterventionsModule", {})
    locs = ps.get("contactsLocationsModule", {}).get("locations", []) or []
    countries: List[str] = []
    for loc in locs:
        c = loc.get("country")
        if c and c not in countries:
            countries.append(c)
    return ClinicalTrial(
        nct_id=nct,
        title=ident.get("briefTitle", ""),
        official_title=ident.get("officialTitle", ""),
        status=status.get("overallStatus", ""),
        phases=design.get("phases", []) or [],
        study_type=design.get("studyType", ""),
        conditions=ps.get("conditionsModule", {}).get("conditions", []) or [],
        interventions=[f"{i.get('name', '')}" + (f" ({i['type']})" if i.get("type") else "")
                       for i in arms.get("interventions", []) or []],
        enrollment=(design.get("enrollmentInfo") or {}).get("count"),
        sponsor=(ps.get("sponsorCollaboratorsModule", {}).get("leadSponsor") or {}).get("name", ""),
        countries=countries,
        start_date=(status.get("startDateStruct") or {}).get("date", ""),
        primary_completion_date=(status.get("primaryCompletionDateStruct") or {}).get("date", ""),
        first_posted=(status.get("studyFirstPostDateStruct") or {}).get("date", ""),
        last_updated=(status.get("lastUpdatePostDateStruct") or {}).get("date", ""),
        brief_summary=" ".join((ps.get("descriptionModule", {}).get("briefSummary") or "").split()),
        topics=[topic] if topic else [],
        has_results=bool(study.get("hasResults")),
        results_first_posted=(status.get("resultsFirstPostDateStruct") or {}).get("date", ""),
    )


class ClinicalTrialsGovSearcher(TrialSearcher):
    def __init__(self, *, max_results: int = 10, statuses: Sequence[str] = RECRUITING_STATUSES,
                 fetch: Optional[Fetcher] = None) -> None:
        self.max_results = max_results
        self.statuses = tuple(statuses)
        self.fetch = fetch or http_get

    def search_trials(self, topic_id: str, condition: str, intervention: str = "",
                      term: str = "") -> List[ClinicalTrial]:
        """``term`` (optional) must also match anywhere in the record, e.g. "knee"."""
        if not condition:
            return []
        params = {
            "query.cond": condition,
            "filter.overallStatus": ",".join(self.statuses),
            "sort": "StudyFirstPostDate:desc",
            "pageSize": str(self.max_results),
            "format": "json",
        }
        if intervention:
            params["query.intr"] = intervention
        if term:
            params["query.term"] = term
        data = json.loads(self.fetch(API, params))
        trials = [parse_study(s, topic_id) for s in data.get("studies", [])]
        return [t for t in trials if t is not None]


def fetch_trial(nct_id: str, fetch: Optional[Fetcher] = None) -> Optional[ClinicalTrial]:
    """One registered trial by NCT number (any status), or None if the registry has none."""
    data = json.loads((fetch or http_get)(f"{API}/{nct_id}", {"format": "json"}))
    return parse_study(data, "") if data else None
