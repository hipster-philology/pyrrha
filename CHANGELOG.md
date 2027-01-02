# Pyrrha

## Unreleased

Upgrading requires a database migration (`python manage.py db-upgrade`) and `python manage.py translate compile`.

* Values missing from the control list are highlighted in the annotation table and can be added to the custom dictionary in place.
* One lemma, POS and morph correction can be applied to selected lines.
* A lemma correction can be applied to every token with the old lemma.
* Search can filter tokens on their neighbours.
* Lemma lists accept a gloss (`lemma<TAB>gloss`); morph lists accept a `POS` column restricting each value.
* In morphology search, `|` now means OR only when surrounded by spaces.
* Similar tokens are no longer selected by default.
* In lists of values, the Tab key types a tabulation, POS can be separated by commas, headers are not case\n  sensitive, and a missing label or header is reported instead of being saved or failing without a reason.\n* Autocomplete suggestions are sorted.
* Fixed: corpus menu on the control list switch page, radio buttons of the corpus creation form, spaces around
  values of POS lists.
* Fixed: batch corrections, and saves on corpora hiding the gloss column, no longer erase glosses.

## Migrations

* run `python manage.py db-upgrade add-columns` to upgrade Pyrrha
