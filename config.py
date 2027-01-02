import os
from app.lemmatizers import LemmatizerService, default_lemmatizers
from typing import List
from sqlalchemy.pool import NullPool

basedir = os.path.abspath(os.path.dirname(__file__))
SECRET_KEY_PLACEHOLDER = 'SECRET_KEY_ENV_VAR_NOT_SET'


class Config:
    APP_NAME = 'Pyrrha'
    if os.environ.get('SECRET_KEY'):
        SECRET_KEY = os.environ.get('SECRET_KEY')
    else:
        SECRET_KEY = SECRET_KEY_PLACEHOLDER
        print('SECRET KEY ENV VAR NOT SET! SHOULD NOT SEE IN PRODUCTION')
    # SQLALCHEMY_COMMIT_ON_TEARDOWN = True
    # Deprecated
    SQLALCHEMY_COMMIT_ON_TEARDOWN = False
    template_folder = os.path.join(basedir, "app", "templates")
    static_folder = os.path.join(basedir, "app", "statics")
    # SQLALCHEMY_ECHO = True

    # Email
    MAIL_SERVER = os.environ.get('MAIL_SERVER')
    MAIL_PORT = int(os.environ.get('MAIL_PORT', 587))
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', 'true').lower() in ('1', 'true', 'yes', 'on')
    MAIL_USE_SSL = os.environ.get('MAIL_USE_SSL', 'false').lower() in ('1', 'true', 'yes', 'on')
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER')
    SEND_MAIL_STATUS = os.environ.get('SEND_MAIL_STATUS', True)

    # Admin account
    ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD') or 'admin'
    ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL') or 'ppa-admin@ppa.fr'
    EMAIL_SUBJECT_PREFIX = '[{}]'.format(APP_NAME)
    EMAIL_SENDER = '{app_name} Admin <{email}>'.format(app_name=APP_NAME, email=MAIL_USERNAME)

    # Explicit SameSite=Lax so browsers refuse to send the session cookie on
    # cross-origin POST/PATCH/DELETE — this is the primary CSRF defence for
    # fetch-based API endpoints.
    SESSION_COOKIE_SAMESITE = 'Lax'

    # Host names the application answers to, comma separated. Links sent by email (password reset,
    # invitations) are built from the host of the request, which must therefore be a known one.
    TRUSTED_HOSTS = [host.strip() for host in os.environ.get("PYRRHA_TRUSTED_HOSTS", "").split(",")
                     if host.strip()] or None

    # Where the compiled translation catalogs live (absolute, so it does not depend on the working directory)
    BABEL_TRANSLATION_DIRECTORIES = os.path.join(basedir, "translations")

    # Interface languages: locale code -> name in that language
    LANGUAGES = {
        'en': 'English',
        'fr': 'Français',
        'bo_CN': 'བོད་ཡིག',
    }

    # Largest text accepted in a text field, in megabytes (0: no limit). Set it to what the web server
    # accepts (e.g. nginx client_max_body_size), so that users get a message instead of an error page.
    TEXTFIELD_MAX_SIZE = float(os.environ.get("PYRRHA_TEXTFIELD_MAX_SIZE") or 0)

    # Defaults
    PAGINATION_DEFAULT_TOKENS = 100
    CORPUS_UPLOAD_CHUNK_SIZE = int(os.environ.get("CORPUS_UPLOAD_CHUNK_SIZE", 2000))
    PENDING_CORPUS_MAX_AGE_HOURS = int(os.environ.get("PENDING_CORPUS_MAX_AGE_HOURS", 24))

    # Instance-specific overrides, kept out of git: templates/ (override any template),
    # static/ (served at /custom-static/, custom.css is loaded on every page)
    CUSTOM_DIR = os.environ.get('PYRRHA_CUSTOM_DIR') or os.path.join(basedir, 'instance', 'custom')

    # Lemmatizer (until Deucalion client)
    # Overridable without touching git: $PYRRHA_LEMMATIZERS_FILE or instance/lemmatizers.json
    LEMMATIZERS: List[LemmatizerService] = default_lemmatizers(basedir)

    # Change automatically the Postgresql instance language if not english
    FORCE_PSQL_EN_LOCALE = True

    @staticmethod
    def init_app(app):
        pass


class ProductionConfig(Config):
    """Production settings: refuses to start with the development defaults."""
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = True
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"

    # Unset (or left to "admin"), a random password is generated when the account is created
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD") if os.environ.get("ADMIN_PASSWORD") != "admin" else None

    # e.g. postgresql+psycopg://user:password@localhost:5432/pyrrha
    SQLALCHEMY_DATABASE_URI = os.environ.get("PROD_DATABASE_URL")

    @staticmethod
    def init_app(app):
        if not app.config.get("SQLALCHEMY_DATABASE_URI"):
            raise RuntimeError("PROD_DATABASE_URL environment variable must be set in production.")
        if app.config.get("SECRET_KEY") in (None, "", SECRET_KEY_PLACEHOLDER):
            raise RuntimeError(
                "SECRET_KEY environment variable must be set to a random secret in production."
            )
        if not app.config.get("TRUSTED_HOSTS"):
            raise RuntimeError(
                "PYRRHA_TRUSTED_HOSTS environment variable must list the host names of the site "
                "in production, e.g. pyrrha.example.org"
            )


class DevelopmentConfig(Config):
    DEBUG = True
    ASSETS_DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.environ.get('DEV_DATABASE_URL') or \
        "postgresql+psycopg://user:pwd@localhost:5432/data-dev"

    # Email
    MAIL_SERVER = os.environ.get('MAIL_SERVER') or 'smtp.mailgun.org'
    MAIL_PORT = 465
    MAIL_USE_TLS = False
    MAIL_USE_SSL = True
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER')

    ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD') or 'admin'
    ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL') or 'ppa-admin@ppa.fr'
    EMAIL_SUBJECT_PREFIX = '[{}]'.format(Config.APP_NAME)
    SEND_MAIL_STATUS = os.environ.get('SEND_MAIL_STATUS', False)
    EMAIL_SENDER = '{app_name} Admin <{email}>'.format(app_name=Config.APP_NAME, email=MAIL_USERNAME)

    BABEL_TRANSLATION_DIRECTORIES = os.path.join(os.path.dirname(__file__), "translations")

    @staticmethod
    def init_app(app):
        print('THIS APP IS IN DEBUG MODE. YOU SHOULD NOT SEE THIS IN PRODUCTION.')


class BaseTestConfig(Config):
    """Test configuration base class."""
    DEBUG = True
    ASSETS_DEBUG = True

    # Disable CSRF for login purpose
    WTF_CSRF_ENABLED = False

    # Tests never talk to a mail server
    MAIL_SUPPRESS_SEND = True

    # Email
    MAIL_SERVER = os.environ.get('MAIL_SERVER') or 'smtp.mailgun.org'
    MAIL_PORT = 465
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS') or False
    MAIL_USE_SSL = os.environ.get('MAIL_USE_SSL') or True
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER')
    SEND_MAIL_STATUS = os.environ.get('SEND_MAIL_STATUS', False)

    ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD') or 'admin'
    ADMIN_EMAIL = os.environ.get('ADMIN_EMAIL') or 'ppa-admin@ppa.fr'
    EMAIL_SUBJECT_PREFIX = '[{}]'.format(Config.APP_NAME)
    EMAIL_SENDER = '{app_name} Admin <{email}>'.format(app_name=Config.APP_NAME, email=MAIL_USERNAME)

    LEMMATIZERS = [
        LemmatizerService(
            "Dummy lemmatizer",
            "http://localhost:4567/lemma",
            provider="ProviderInstitution",
            ui="someui.com",
            apa="Clérice et al. 2019",
            bibtex="""@article{camps2021corpus,
	title        = {Corpus and Models for Lemmatisation and POS-tagging of Old French},
	author       = {Camps, Jean-Baptiste and Cl{\'e}rice, Thibault and Duval, Fr{\'e}d{\'e}ric and Kanaoka, Naomi and Pinche, Ariane and others},
	year         = 2021,
	journal      = {arXiv preprint arXiv:2109.11442},
	keywords     = {Old French}
}"""
        )
    ]

    @staticmethod
    def init_app(app):
        print('THIS APP IS IN DEBUG MODE. YOU SHOULD NOT SEE THIS IN PRODUCTION.')


class SQLiteTestConfig(BaseTestConfig):
    SQLALCHEMY_DATABASE_URI = os.environ.get('TEST_DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'data-test.sqlite')
    SQLALCHEMY_ENGINE_OPTIONS = {"poolclass": NullPool}


class PostgreSQLTestConfig(BaseTestConfig):
    SQLALCHEMY_DATABASE_URI = os.environ.get('TEST_DATABASE_URL') or \
        'postgresql+psycopg:///data-test'
    SQLALCHEMY_ENGINE_OPTIONS = {"poolclass": NullPool}


config = {
    "dev": DevelopmentConfig,
    "prod": ProductionConfig,
    "test": PostgreSQLTestConfig if os.environ.get("TEST_DBMS", "sqlite").lower() == "postgresql" else SQLiteTestConfig
}
