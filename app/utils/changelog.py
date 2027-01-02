"""The News page is read from CHANGELOG.md: one entry per "## " title."""
import os
import re
from typing import List, NamedTuple

import markdown
from markupsafe import Markup

PATH = os.path.join(os.path.dirname(__file__), "..", "..", "CHANGELOG.md")

#: Entries and parts of entries written for the people who run the application
HIDDEN_ENTRIES = ("migrations",)
HIDDEN_PARTS = ("upgrading",)


class Entry(NamedTuple):
    title: str
    body: Markup


def read_changelog(path: str = PATH) -> List[Entry]:
    """ Entries of the changelog, in the order of the file (newest first) """
    try:
        with open(path, encoding="utf-8") as f:
            text = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S)
    except OSError:
        return []
    entries = []
    for chunk in re.split(r"^## +", text, flags=re.M)[1:]:
        title, _, body = chunk.partition("\n")
        if title.strip().lower() in HIDDEN_ENTRIES:
            continue
        parts = re.split(r"^(?=### )", body, flags=re.M)
        body = "".join(
            part for part in parts
            if not (part.startswith("### ") and part[4:].split("\n")[0].strip().lower() in HIDDEN_PARTS)
        )
        # The file comes with the code, it is not user input
        entries.append(Entry(title.strip(), Markup(markdown.markdown(body))))
    return entries
