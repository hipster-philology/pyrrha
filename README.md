Pyrrha
======

[![Coverage Status](https://coveralls.io/repos/github/hipster-philology/pyrrha/badge.svg?branch=dev)](https://coveralls.io/github/hipster-philology/pyrrha?branch=dev)
[![Test library](https://github.com/hipster-philology/pyrrha/actions/workflows/test.yml/badge.svg?branch=dev)](https://github.com/hipster-philology/pyrrha/actions/workflows/test.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.2325427.svg)](https://doi.org/10.5281/zenodo.2325427)


Pyrrha is a simple Python Flask WebApp to fasten the post-correction
of lemmatized and morpho-syntactic tagged corpora.

# How to cite

This web application and its maintenance is done by Julien Pilla (@MrGecko) and Thibault Clérice (@ponteineptique). As software is research
please cite the software if you use it using the following informations:

```latex
@software{thibault_clerice_2019_3524771,
  author       = {Clérice, Thibault and Janès, Juliette and Pilla, Julien and Camps, Jean-Baptiste and Pinche, Ariane and Gille-Levenson, Matthias and Jolivet, Vincent},
  title        = {Pyrrha, A language independant post correction app for POS and lemmatization},
  month        = nov,
  year         = 2024,
  publisher    = {Zenodo},
  version      = {4.0.0},
  doi          = {10.5281/zenodo.2325427},
  url          = {https://doi.org/10.5281/zenodo.2325427}
}
```

# They used Pyrrha

You can find a set of projects and papers that used us in [the `examples.bib` file](examples.bib).

## Update the translations

From the root directory, run:

`pybabel compile -d translations`

See "Update the translations" below for the whole workflow.

## Demo
![Pandora Post-Correction Editor](./demo.gif)

## Install

Start by cloning the repository, and moving inside the created folder

```bash
git clone https://github.com/hipster-philology/pyrrha.git
cd pyrrha/
```

Create a virtual environment, source it, and run:

```bash
pip install -r requirements.txt
python manage.py --config dev db-create
```

## Deploying

Pyrrha does not ship any instance-specific deployment settings: keep them outside of the checkout so that `git pull --ff-only` never conflicts.

- WSGI entry point: `wsgi.py` (`gunicorn wsgi:app`). The config name defaults to `prod`; override it with `PYRRHA_CONFIG`.
- Secrets and mail settings come from environment variables (`SECRET_KEY`, `PROD_DATABASE_URL`, `PYRRHA_TRUSTED_HOSTS`, `ADMIN_PASSWORD`, `ADMIN_EMAIL`, `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USE_SSL`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`).
- Lemmatizer services are read from, in order: `$PYRRHA_LEMMATIZERS_FILE`, `instance/lemmatizers.json` (git-ignored), then the bundled `app/lemmatizers_default.json`. The file is a JSON list of objects with the fields `title`, `uri`, `provider`, `bibtex`, `apa` and optionally `ui`.
- Instance-specific branding: `$PYRRHA_CUSTOM_DIR` (default `instance/custom`) may contain `templates/` (overrides any built-in template) and `static/` (served at `/custom-static/`; `custom.css` is linked on every page).
- Logs: set `LOG_FILE` / `LOG_LEVEL`.
- On each upgrade: `pip install -r requirements.txt`, `python manage.py --config prod db-upgrade`, `python manage.py translate compile`, then restart the service.

## Run

```bash
python manage.py --config dev run
```

### Creating a new user locally

1. Run the application
2. Click register and register. Remember to note the user email you register with.
3. Stop the application
4. Run `python manage.py edit-user [EMAIL] --confirm-mail --role Administrator` or simply 
`python manage.py edit-user [EMAIL] --confirm-mail` if you don't want administrator role. Replace `[EMAIL]`
with the mail you used. If you are simply running it for yourself, we would definitely recommend to use the Administrator role though.
5. Run the application, login and enjoy !

## Update the translations

The interface is available in English (the source language), French (`fr`) and Tibetan (`bo_CN`).
The catalogs live in `translations/<language>/LC_MESSAGES/messages.po`. The compiled
`messages.mo` files are not versioned: **compile the translations every time you deploy**.

From the root directory, run:

`python manage.py translate compile`

If you changed a template, a flash message or a form label (strings are wrapped in `_()`
in templates and Python code, and in `_l()` for module-level form labels):

```sh
python manage.py translate update
# Translate the new entries in translations/<language>/LC_MESSAGES/messages.po, check the
# entries flagged "fuzzy" (they are guesses and ignored until you remove the flag), and then do
python manage.py translate compile
```

Write whole sentences in `_()`, with named placeholders (`_("Hello %(name)s", name=name)`),
and never build a sentence out of several translated pieces: word order and agreement differ between languages.

If you want to add a language, add it to `LANGUAGES` in `config.py` and run

```sh
python manage.py translate init de
python manage.py translate update
python manage.py translate compile
```

## CLI Reference

All commands are run via `manage.py`. Pass `--config <name>` to select the
environment — `dev` (default), `prod`, or `test`.

The `prod` environment refuses to start unless the `SECRET_KEY` environment
variable is set to a random secret, and `PYRRHA_TRUSTED_HOSTS` lists the host
names of the site (e.g. `pyrrha.example.org`). `db-create` creates the
administrator account (`ADMIN_EMAIL`, default `ppa-admin@ppa.fr`) with
`ADMIN_PASSWORD`; if that is unset, `prod` generates a password and prints it once. In `prod`, session and remember-me cookies are `Secure`,
`HttpOnly` and `SameSite=Lax`, so the site must be served over HTTPS.

```
python manage.py --config <env> <command> [options]
```

### Database setup

| Command | Description |
|---|---|
| `db-create` | Create the database (if it doesn't exist) and apply all Alembic migrations. Run this once on a fresh install. |
| `db-recreate` | Drop and recreate the database. **Destroys all data — do not use in production.** |
| `db-fixtures` | Load demo corpora (Wauchier, Floovant) for local testing. |

### Schema migrations (Alembic)

Pyrrha uses [Alembic](https://alembic.sqlalchemy.org/) (via Flask-Migrate) for schema versioning. All `db-migrate` / `db-upgrade` commands below wrap Alembic.

| Command | Description |
|---|---|
| `db-migrate -m "message"` | Auto-generate a new migration from model changes. Review the generated file in `migrations/versions/` before applying. |
| `db-upgrade [--revision head]` | Apply all pending migrations (default: up to `head`). |
| `db-downgrade [--revision -1]` | Revert migrations (default: one step back). |
| `db-current` | Show the currently applied revision. |
| `db-history` | List all migrations and their status. |
| `db-stamp <revision>` | Mark the database as being at `revision` **without** running any SQL. Use `head` when onboarding an existing database that was created before Alembic was introduced — this tells Alembic "the schema is already current". |

**Typical development workflow for a schema change:**

```bash
# 1. Edit the model in app/models/
# 2. Generate the migration
python manage.py --config dev db-migrate -m "Add gloss column to word_token"
# 3. Review migrations/versions/<hash>_add_gloss_column_to_word_token.py
# 4. Apply it
python manage.py --config dev db-upgrade
```

**Onboarding an existing production database:**

```bash
# Run once after upgrading to a version that introduced Alembic
python manage.py --config prod db-stamp head
# From now on, use db-upgrade for all future schema changes
python manage.py --config prod db-upgrade
```

### Database backup

```bash
python manage.py --config prod db-dump /backups/pyrrha_$(date +%Y%m%d).dump
```

For PostgreSQL, this calls `pg_dump --format=custom` and writes a binary dump
that can be restored with `pg_restore`. For SQLite, it copies the database file.

### Corpus management

| Command | Description |
|---|---|
| `corpus-list` | List all corpora with their IDs. |
| `corpus-from-file NAME --corpus FILE [--lemma FILE] [--POS FILE] [--morph FILE] [--left N] [--right N]` | Create a corpus from a TSV token file plus optional allowed-value lists. |
| `corpus-from-dir NAME <dir>` | Create a corpus from a directory containing `tokens.csv`, `allowed_lemma.txt`, `allowed_pos.txt`, `allowed_morph.csv`. |
| `corpus-dump <ID> --path <dir>` | Export a corpus (tokens + allowed values) to a directory. Use `corpus-list` to find the ID. |

### User management

```bash
# Confirm email and grant Administrator role
python manage.py edit-user someone@example.com --confirm-mail --role Administrator

# Confirm email only
python manage.py edit-user someone@example.com --confirm-mail
# Forgotten password, without e-mails: asks for the new one
python manage.py edit-user someone@example.com --password
```

## How to contribute

- See [Contribute.md](CONTRIBUTING.md)

## Maintainers

- [Thibault Clérice](https://github.com/ponteineptique)
- Juliette Janès

## Past maintainers

- [Julien Pilla](https://github.com/MrGecko)

## Contributors

- [Lungsang-bod](https://github.com/Lungsang-bod)
- [Jean-Baptiste Camps](https://github.com/Jean-Baptiste-Camps)
- [Ariane Pinche](https://github.com/ArianePinche)
- [Vincent Jolivet](https://github.com/architexte)
- [ngawangtrinley](https://github.com/ngawangtrinley)
- [FrFerry](https://github.com/FrFerry)
- [saisiddhant12](https://github.com/saisiddhant12)
- [jhrdt](https://github.com/jhrdt)
- [AdityaJ7](https://github.com/AdityaJ7)

## Source

This app is wished to be simple and local at the moment (No User system). But to keep in the abilities to extend and use
other systems, we based some of our decisions on https://github.com/hack4impact/flask-base/ and the general structure is following theirs.
