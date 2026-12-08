"""Source adapters — where the reviewer's input text comes from.

The core never fetches literature itself; it depends on the ``LiteratureSearcher`` port and
on source adapters like these. ``LocalAbstractSource`` reads human-provided abstracts from
disk so the ClaudeAIReviewer can review real text (never fabricated). ``PubMedSearcher``
(``LiteratureSearcher`` port) and ``ClinicalTrialsGovSearcher`` (``TrialSearcher`` port)
are the real Literature Discovery adapters.
"""
from __future__ import annotations

from .clinicaltrials import ClinicalTrialsGovSearcher
from .local_abstracts import LocalAbstractSource
from .pubmed import PubMedSearcher

__all__ = ["ClinicalTrialsGovSearcher", "LocalAbstractSource", "PubMedSearcher"]
