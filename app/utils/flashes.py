from flask import flash
from flask_babel import gettext as _

from app.models import AllowedLemma


def flash_duplicated_lemmas(lines):
    """ Warns that some lemmas were given more than once, and kept only once """
    duplicates = AllowedLemma.duplicates(lines or [])
    if duplicates:
        flash(_("Duplicated lemmas were added only once: %(lemmas)s", lemmas=", ".join(duplicates[:20])),
              category="warning")
