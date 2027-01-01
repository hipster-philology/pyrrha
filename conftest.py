import os

from sqlalchemy.engine import make_url
from sqlalchemy_utils import create_database, database_exists


def _use_one_database_per_worker():
    """ Tests drop and create their tables: with pytest-xdist (`pytest -n auto`), every worker needs
    its own database. This runs before config.py reads TEST_DATABASE_URL.
    """
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    if not worker:
        return
    if os.environ.get("TEST_DBMS", "sqlite").lower() == "postgresql":
        default = "postgresql+psycopg:///data-test"
    else:
        default = "sqlite:///" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "data-test.sqlite")
    url = make_url(os.environ.get("TEST_DATABASE_URL") or default)
    stem, extension = os.path.splitext(url.database)
    url = url.set(database="{}-{}{}".format(stem, worker, extension))
    os.environ["TEST_DATABASE_URL"] = url.render_as_string(hide_password=False)
    # Some tests expect the database to exist already
    if not database_exists(url):
        create_database(url)


_use_one_database_per_worker()
