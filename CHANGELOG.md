# Pyrrha

<!-- This file is also the News page of the application. Each "## " title is one entry; write for the people
     who correct texts. The "### Upgrading" parts and the "## Migrations" entry are not shown there. -->

## Unreleased

### New

* **Unknown values stand out.** Values missing from the control list are highlighted in the annotation table, and you can add them to the corpus dictionary on the spot.
* **Correct several lines at once.** Tick lines and apply one lemma, POS or morphology to all of them.
* **Correct a lemma everywhere.** A lemma correction can be applied to every token with the old lemma, whatever its form.
* **Search by context.** Filter tokens on the words before or after them.
* **Glosses and POS restrictions.** Lemma lists accept a gloss (`lemma<TAB>gloss`); morphology lists accept a `POS` column.
* **News page**, and usage statistics for administrators.
* Lemmatization services show whether they are online.
* Public control lists can be made private again.

### Changed

* Similar tokens are no longer selected by default.
* In morphology search, `|` means OR only when surrounded by spaces.
* Suggestions are sorted.
* In lists of values, the Tab key types a tabulation, POS can be separated by commas and column names ignore capitals.
* Lemmas given twice are added once, with a warning.

### Security

* Private control lists can no longer be read or attached by people who do not have access to them.
* Managing the users of a corpus, or creating a corpus on a shared list, no longer changes that list for its other users.
* Notes and bibliographies can no longer contain scripts.
* Publishing a list and switching the list of a corpus can no longer be triggered by a link.
* The administrator account no longer has a fixed password, and links sent by email only use the host names of the site.

### Fixed

* Batch corrections no longer erase glosses.
* The corpus menu stays on the page to switch control lists.
* The radio buttons of the corpus creation form work when clicked.
* POS suggestions from the corpus dictionary are no longer empty.
* A list with a missing column name or an empty value is refused with a clear message.

### Upgrading

* Run `pip install -r requirements.txt` (new: `nh3`), `python manage.py db-upgrade` and `python manage.py translate compile`.
* **Required in production:** set `PYRRHA_TRUSTED_HOSTS` to the host names of the site (comma separated), or the application does not start.
* **Check the administrator account:** earlier versions always created it with the password `admin`. `db-upgrade` warns if it is unchanged.
* Optional: `PYRRHA_TEXTFIELD_MAX_SIZE` (megabytes) warns users before they send a text the web server would refuse.
* A forgotten password can be reset with `python manage.py edit-user EMAIL --password`.

## Migrations

* run `python manage.py db-upgrade add-columns` to upgrade Pyrrha
