import hashlib
import os
import logging
from flask import Flask, g, url_for, send_from_directory, abort
from jinja2 import ChoiceLoader, FileSystemLoader

from flask_compress import Compress
from flask_login import LoginManager
from flask_mail import Mail
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from flask_babel import Babel, get_locale as get_babel_locale
from sqlalchemy.engine import Engine
from .ext_config import get_locale
from .markdown_ext import render_markdown
from sqlite3 import Connection as SQLite3Connection


basedir = os.path.abspath(os.path.dirname(__file__))

mail = Mail()
db = SQLAlchemy()
migrate = Migrate()
csrf = CSRFProtect()
compress = Compress()
babel = Babel()
# Set up Flask-Login
login_manager = LoginManager()
login_manager.session_protection = 'strong'
login_manager.login_view = 'account.login'

logging.basicConfig(filename=os.environ.get('LOG_FILE', './pyrrha_corpus_creation.log'),
                    level=os.environ.get('LOG_LEVEL', 'INFO').upper(),
                        format='%(asctime)s %(levelname)s %(name)s %(message)s')

logger = logging.getLogger(__name__)


def _build_static_hashes(static_folder):
    hashes = {}
    if not static_folder or not os.path.isdir(static_folder):
        return hashes
    for root, _, files in os.walk(static_folder):
        for fname in files:
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, static_folder).replace(os.sep, '/')
            with open(full, 'rb') as fh:
                hashes[rel] = hashlib.md5(fh.read()).hexdigest()[:8]
    return hashes


def _setup_custom_dir(app):
    """ Instance-specific templates and static files, outside of the code base.

    ``<CUSTOM_DIR>/templates`` takes precedence over the built-in templates and
    ``<CUSTOM_DIR>/static`` is served at ``/custom-static/``. ``custom.css`` is
    linked from every page when present.
    """
    custom_dir = app.config.get("CUSTOM_DIR")
    templates = os.path.join(custom_dir, "templates") if custom_dir else None
    static = os.path.join(custom_dir, "static") if custom_dir else None

    if templates and os.path.isdir(templates):
        app.jinja_loader = ChoiceLoader([FileSystemLoader(templates), app.jinja_loader])

    has_static = bool(static and os.path.isdir(static))

    @app.route("/custom-static/<path:filename>", endpoint="custom_static")
    def custom_static(filename):
        if not has_static:
            abort(404)
        return send_from_directory(static, filename)

    @app.context_processor
    def _inject_custom_css():
        css = os.path.join(static, "custom.css") if has_static else None
        if css and os.path.isfile(css):
            return dict(custom_css_url=url_for("custom_static", filename="custom.css",
                                               v=int(os.path.getmtime(css))))
        return dict(custom_css_url=None)


def create_app(config_name="dev"):
    """ Create the application """
    from config import config

    app = Flask(
        __name__,
        template_folder=config[config_name].template_folder,
        static_folder=config[config_name].static_folder,
        static_url_path="/statics"
    )
        
    if not isinstance(config_name, str):
        app.config.from_object(config)
    else:
        app.config.from_object(config[config_name])

    # SQLite does not perform CASE SENSITIVE LIKEs by default.
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:"):
        @db.event.listens_for(Engine, "connect")
        def _set_sqlite_case_insensitive_pragma(dbapi_con, connection_record):
            """ This ensures that SQLite is not case-insensitive when using LIKEs"""
            if isinstance(dbapi_con, SQLite3Connection):
                dbapi_con.execute("PRAGMA case_sensitive_like=ON;")
                dbapi_con.execute("PRAGMA foreign_keys=ON;")

    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    config[config_name].init_app(app)

    # Set up extensions
    mail.init_app(app)
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    compress.init_app(app)
    app.jinja_env.filters["markdown"] = render_markdown
    babel.init_app(app, locale_selector=get_locale)



    _setup_custom_dir(app)

    # Register Jinja template functions
    from .main import main as main_blueprint
    app.register_blueprint(main_blueprint)

    from .account import account as account_blueprint
    app.register_blueprint(account_blueprint, url_prefix='/account')

    from .admin import admin as admin_blueprint
    app.register_blueprint(admin_blueprint, url_prefix='/admin')

    from .configurations import configuration as configurations_blueprint
    app.register_blueprint(configurations_blueprint)

    from .control_lists import control_lists_bp
    app.register_blueprint(control_lists_bp)

    @app.context_processor
    def _inject_locale():
        return dict(current_locale=str(get_babel_locale() or 'en'))

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    # Static file cache-busting via versioned URLs
    if app.debug:
        @app.context_processor
        def _versioned_url_for():
            def dated_url_for(endpoint, **values):
                if endpoint == 'static':
                    filename = values.get('filename', '')
                    filepath = os.path.join(app.static_folder, filename)
                    if os.path.isfile(filepath):
                        with open(filepath, 'rb') as fh:
                            values['v'] = hashlib.md5(fh.read()).hexdigest()[:8]
                return url_for(endpoint, **values)
            return dict(url_for=dated_url_for)
    else:
        _hashes = _build_static_hashes(app.static_folder)

        @app.context_processor
        def _versioned_url_for():
            def dated_url_for(endpoint, **values):
                if endpoint == 'static':
                    h = _hashes.get(values.get('filename', ''))
                    if h:
                        values['v'] = h
                return url_for(endpoint, **values)
            return dict(url_for=dated_url_for)

    return app

    
