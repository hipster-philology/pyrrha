import json
import os
from typing import List, Optional
from dataclasses import dataclass


@dataclass
class LemmatizerService:
    title: str   # e.g. "Old French"
    uri: str  # Current address
    provider: str  # e.g. Deucalion at Ecole nationale des Chartes
    bibtex: str  # Citation Scheme
    apa: str  # APA equivalent
    ui: Optional[str] = None


def load_lemmatizers(path: str) -> List[LemmatizerService]:
    """Load lemmatizer services from a JSON file (a list of objects with the
    fields of :class:`LemmatizerService`)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError("Invalid lemmatizers file {}: {}".format(path, e)) from e
    if not isinstance(data, list):
        raise ValueError("Invalid lemmatizers file {}: expected a JSON list".format(path))
    try:
        return [LemmatizerService(**item) for item in data]
    except TypeError as e:
        raise ValueError("Invalid lemmatizer entry in {}: {}".format(path, e)) from e


def default_lemmatizers(basedir: str) -> List[LemmatizerService]:
    """Resolve the lemmatizers list: ``$PYRRHA_LEMMATIZERS_FILE``, then
    ``instance/lemmatizers.json``, then the tracked defaults."""
    candidates = [
        os.environ.get("PYRRHA_LEMMATIZERS_FILE"),
        os.path.join(basedir, "instance", "lemmatizers.json"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return load_lemmatizers(path)
    if os.environ.get("PYRRHA_LEMMATIZERS_FILE"):
        raise ValueError("PYRRHA_LEMMATIZERS_FILE points to a missing file: {}".format(
            os.environ["PYRRHA_LEMMATIZERS_FILE"]))
    return load_lemmatizers(os.path.join(os.path.dirname(__file__), "lemmatizers_default.json"))
