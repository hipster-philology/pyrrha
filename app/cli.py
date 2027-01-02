import click
import os
import subprocess

from config import Config
from app.models import Role, User, ControlLists
from . import create_app, db
import flask_migrate
from .models import (
    Corpus,
    Column,
    AllowedPOS,
    AllowedLemma,
    AllowedMorph,
    WordToken
)
from app.utils.forms import create_input_format_convertion
from sqlalchemy_utils import database_exists, create_database
from sqlalchemy import text
import logging

app = None


DEFAULT_FILENAMES = {
    "tokens": "tokens.csv",
    "POS": "allowed_pos.txt",
    "lemma": "allowed_lemma.txt",
    "morph": "allowed_morph.csv"
}

def make_cli():
    """ Creates a Command Line Interface for everydays tasks

    :return: Click groum
    """
    @click.group()
    @click.option('--config', default="dev")
    def cli(config):
        """ Generates the client"""
        click.echo("Loading the application")
        global app
        app = create_app(config)

    @click.command("edit-user")
    @click.argument("user_id_or_email")
    @click.option("--confirm-mail", "is_confirmed", is_flag=True,
                  help="Confirm mail address.")
    @click.option("--role", "role", type=click.Choice(['User', 'Administrator'], case_sensitive=False), required=False,
                  help="Set role.")
    @click.option("--password", "reset_password", is_flag=True,
                  help="Set a new password (asked for, never passed on the command line).")
    def edit_user(user_id_or_email, is_confirmed=False, role=None, reset_password=False):
        """Edits a user by id or email
        """
        with app.app_context():
            if user_id_or_email.isnumeric():
                user = User.query.filter(User.id == int(user_id_or_email)).first()
                user_id = user.id if user else None
                if not user:
                    click.echo(f"User with id '{user_id}' not found.")
                    return
            else:
                user = User.query.filter(User.email == user_id_or_email).first()
                user_id = user.id if user else None
                if not user_id:
                    click.echo(f"User with email '{user_id_or_email}' not found.")
                    return
            
            if reset_password:
                user.password = click.prompt("New password", hide_input=True, confirmation_prompt=True)
                db.session.commit()
                click.echo("Password changed.")

            if is_confirmed and not user.confirmed:
                User.query.filter(User.id == user_id).update({User.confirmed: True})
                db.session.commit()
            
            if role is not None:
                new_role = Role.query.filter(Role.name == role.title()).first()
                if user.role_id != new_role.id:      
                    User.query.filter(User.id == user_id).update({User.role_id: new_role.id})
                    db.session.commit()

    def warn_default_admin_password():
        """ Installations created before the password was configurable may still use "admin" """
        emails = {"ppa-admin@ppa.fr", app.config["ADMIN_EMAIL"].lower()}
        for user in User.query.filter(User.email.in_(emails)):
            if user.password_hash and user.verify_password("admin"):
                click.echo(f"WARNING: {user.email} still has the default password. Change it with: "
                           f"python manage.py --config <name> edit-user {user.email} --password", err=True)

    @click.command("db-create")
    def db_create():
        """ Creates the database and applies all Alembic migrations.
        """
        with app.app_context():
            if not database_exists(db.engine.url):
                create_database(db.engine.url)

            flask_migrate.upgrade()

            Role.add_default_roles()
            User.add_default_users()
            ControlLists.add_default_lists()

            db.session.commit()
            click.echo("Created the database")
            if db.engine.dialect.name == "postgresql":
                lc_messages_query = db.session.execute(text("SHOW lc_messages;"))
                psql_locale = lc_messages_query.fetchone()[0]
                if not psql_locale.startswith("en"):
                    logging.warn(
                        f"Your postgresql instance language is {psql_locale}. Please switch it to 'en_US.UTF-8'..")
                    if Config.FORCE_PSQL_EN_LOCALE:
                        try:
                            db.session.execute(text("SET lc_messages TO 'en_US.UTF-8';"))
                            db.session.commit()
                        except Exception as E:
                            logging.warn(str(E))



    @click.command("db-recreate")
    def db_recreate():
        """ Recreates a local database. You probably should not use this on
        production.
        """
        with app.app_context():
            db.drop_all()
            db.create_all()

            Role.add_default_roles()
            User.add_default_users()
            ControlLists.add_default_lists()

            db.session.commit()
            click.echo("Dropped then recreated the database")

    @click.command("db-fixtures")
    def db_fixtures():
        """ Loads demo/tests data to the database
        """
        with app.app_context():
            from tests.db_fixtures import add_corpus
            add_corpus(
                "wauchier", db, with_token=True, tokens_up_to=None,
                with_allowed_lemma=True, partial_allowed_lemma=False,
                with_allowed_pos=True, partial_allowed_pos=False,
                with_allowed_morph=True)
            add_corpus(
                "floovant", db, with_token=True, tokens_up_to=None,
                with_allowed_lemma=True, partial_allowed_lemma=False,
                with_allowed_pos=True, partial_allowed_pos=False,
                with_allowed_morph=True)
            click.echo("Loaded fixtures to the database")

    @click.command("run")
    def run():
        """ Run the application in Debug Mode [Not Recommended on production]
        """
        app.run()

    @click.command("corpus-from-file", help="Creates a corpus based on file."
                                         "First parameter is the name")
    @click.argument("name")
    @click.option("--corpus", "tokens", type=click.File(), required=True,
                  help="Path of the file containing the pre-annotated corpus tokens")
    @click.option("--lemma", "lemma_file", type=click.File(), help="Path of the file containing the Allowed Lemma")
    @click.option("--POS", "POS_file", type=click.File(), help="Path of the file containing the Allowed POS")
    @click.option("--morph", "morph_file", type=click.File(),
                  help="Path of the file containing the Allowed Morphological tags")
    @click.option("--left", help="Number of words to keep on the left of each token")
    @click.option("--right", help="Number of words to keep on the right of each token")
    def corpus_ingest(
            name, tokens,
            lemma_file=None, POS_file=None, morph_file=None,
            left=None, right=None):

        if lemma_file is not None:
            lemma_file = lemma_file.read()

        if POS_file is not None:
            POS_file = POS_file.read()

        token_reader, lemma, morph, POS = create_input_format_convertion(
            tokens, lemma_file, morph_file, POS_file
        )

        with app.app_context():
            corpus = Corpus.create(
                name,
                word_tokens_dict=token_reader,
                allowed_lemma=lemma,
                allowed_POS=POS,
                allowed_morph=morph,
                context_left=left,
                context_right=right,
                columns=[
                    Column(heading="Lemma"),
                    Column(heading="POS"),
                    Column(heading="Morph"),
                    Column(heading="Similar"),
                ]
            )
            db.session.commit()
            click.echo(
                "Corpus created under the name {} with {} tokens".format(
                    name, corpus.tokens_count
                )
            )

    @click.command("corpus-from-dir",
                   help="Create a corpus based on a folder. File with following names ({}) "
                        "should be in the folder. First parameter is the name".format(
                            ", ".join(DEFAULT_FILENAMES.values())))
    @click.argument("name")
    @click.option("--path", type=click.Path(), required=True,
                  help="Path of the file containing the pre-annotated corpus tokens")
    @click.option("--left", help="Number of words to keep on the left of each token")
    @click.option("--right", help="Number of words to keep on the right of each token")
    def corpus_import(name, path, left=None, right=None):
        # Set the list of paths
        token_path = os.path.join(path, DEFAULT_FILENAMES["tokens"])
        morph_path = os.path.join(path, DEFAULT_FILENAMES["morph"])
        lemma_path = os.path.join(path, DEFAULT_FILENAMES["lemma"])
        pos_path = os.path.join(path, DEFAULT_FILENAMES["POS"])

        # Set the default values
        tokens, lemma, POS, morph = None, None, None, None

        # If the token file does not exist, let's leave this city
        if not os.path.isfile(token_path):
            click.echo("Corpus not found")
            return

        tokens = open(token_path)
        if os.path.isfile(morph_path):
            morph = open(morph_path)
            click.echo("-- Found Morphological Allowed Values")

        if os.path.isfile(lemma_path):
            with open(lemma_path) as file:
                lemma = file.read()
            click.echo("-- Found Lemma Allowed Values")

        if os.path.isfile(pos_path):
            with open(pos_path) as file:
                POS = file.read()
            click.echo("-- Found POS Allowed Values")

        input_tokens, allowed_lemma, allowed_morph, allowed_POS = create_input_format_convertion(
            tokens, lemma, morph, POS
        )
        try:
            with app.app_context():
                data = Corpus.create(
                    name=name, word_tokens_dict=input_tokens,
                    allowed_lemma=allowed_lemma, allowed_morph=allowed_morph,
                    allowed_POS=allowed_POS, context_left=left,
                    context_right=right,
                    columns=[
                        Column(heading="Lemma"),
                        Column(heading="POS"),
                        Column(heading="Morph"),
                        Column(heading="Similar"),
                    ]
                )
                db.session.commit()
                click.echo(data.control_lists_id)
                click.echo("Corpus '{}' (ID : {}) created ".format(
                    name,
                    data.id
                ))
        except Exception as E:
            click.echo(str(E))

        tokens.close()
        if morph:
            morph.close()

    @click.command("corpus-list", help="Shows a list of corpus and their ID")
    def corpus_list():
        scheme = "{}\t| {}"   # Could use a 0 filling to allow for a nicer output
        with app.app_context():
            click.echo(scheme.format("ID", "Name"))
            for corpus in Corpus.query.all():
                click.echo(scheme.format(corpus.id, corpus.name))

    @click.command("corpus-dump", help="Dump corpus identified by {corpus} id. Use corpus-list to have a list of IDs")
    @click.argument("corpus", type=click.INT)
    @click.option("--path", type=click.Path(), required=True, help="Path where the corpus should be saved")
    def corpus_dump(corpus, path):
        with app.app_context():
            if not os.path.exists(path):
                os.makedirs(path)
            corpus = db.session.get(Corpus, corpus)

            # Check that the corpus exists
            if not corpus:
                click.echo("Corpus not found")
                return

            with open(os.path.join(path, DEFAULT_FILENAMES["tokens"]), "w") as file:
                file.write(WordToken.to_input_format(
                    WordToken.query.filter(WordToken.corpus == corpus.id)
                ))
                click.echo("--- Tokens dumped")
            with open(os.path.join(path, DEFAULT_FILENAMES["lemma"]), "w") as file:
                file.write(AllowedLemma.to_input_format(
                    AllowedLemma.query.filter(AllowedLemma.control_list == corpus.control_lists_id)
                ))
                click.echo("--- Allowed Lemma Values dumped")
            with open(os.path.join(path, DEFAULT_FILENAMES["morph"]), "w") as file:
                file.write(AllowedMorph.to_input_format(
                    AllowedMorph.query.filter(AllowedMorph.control_list == corpus.control_lists_id)
                ))
                click.echo("--- Allowed Morphological Values dumped")
            with open(os.path.join(path, DEFAULT_FILENAMES["POS"]), "w") as file:
                file.write(AllowedPOS.to_input_format(
                    AllowedPOS.query.filter(AllowedPOS.control_list == corpus.control_lists_id)
                ))
                click.echo("--- Allowed POS Values dumped")

    @cli.command("db-stamp")
    @click.argument("revision", default="head")
    def db_stamp_cmd(revision):
        """Mark the DB as being at REVISION without running migrations.

        Use 'head' when onboarding an existing database that already has the
        current schema (so Alembic won't try to re-create tables it sees).
        """
        with app.app_context():
            flask_migrate.stamp(revision=revision)
            click.echo(f"Database stamped at revision: {revision}")

    @click.command("db-add", help="Small tool to add new table instead of migrating")
    @click.argument("model")
    def db_add_table(model):
        import app.models as tables
        Model = getattr(tables, model, None)
        if Model:
            with app.app_context():
                Model.__table__.create(db.session.bind, checkfirst=True)
        else:
            click.echo("Model not found.")
            click.echo(
                "Model available: " + ", ".join(sorted([
                    x for x in dir(tables)
                    if x[0] != "_" and x[0].isupper()
                ]))
            )

    # ── Alembic / migration commands ─────────────────────────────────────────

    @click.command("db-migrate")
    @click.option("-m", "--message", default=None, help="Migration message")
    def db_migrate_cmd(message):
        """Auto-generate a new Alembic migration from model changes."""
        with app.app_context():
            flask_migrate.migrate(message=message)

    @click.command("db-upgrade")
    @click.option("--revision", default="head", show_default=True,
                  help="Target revision (default: head)")
    def db_upgrade_cmd(revision):
        """Apply pending Alembic migrations."""
        with app.app_context():
            flask_migrate.upgrade(revision=revision)
            warn_default_admin_password()

    @click.command("db-downgrade")
    @click.option("--revision", default="-1", show_default=True,
                  help="Target revision (default: one step back)")
    def db_downgrade_cmd(revision):
        """Revert the last Alembic migration."""
        with app.app_context():
            flask_migrate.downgrade(revision=revision)

    @click.command("db-current")
    def db_current_cmd():
        """Show the current Alembic revision."""
        with app.app_context():
            flask_migrate.current()

    @click.command("db-history")
    def db_history_cmd():
        """Show Alembic migration history."""
        with app.app_context():
            flask_migrate.history()

    # ── Database dump ─────────────────────────────────────────────────────────

    @click.command("db-dump")
    @click.argument("path")
    def db_dump(path):
        """Dump the full database to PATH.

        For PostgreSQL, PATH should be a file path (pg_dump custom format).
        For SQLite, PATH should be a .sql or .sqlite destination.
        """
        with app.app_context():
            url = db.engine.url
            dialect = db.engine.dialect.name

            if dialect == "postgresql":
                cmd = ["pg_dump", "--format=custom"]
                if url.host:
                    cmd += ["-h", url.host]
                if url.port:
                    cmd += ["-p", str(url.port)]
                if url.username:
                    cmd += ["-U", url.username]
                cmd += ["-f", path]
                if url.database:
                    cmd.append(url.database)

                env = os.environ.copy()
                if url.password:
                    env["PGPASSWORD"] = url.password

                result = subprocess.run(cmd, env=env)
                if result.returncode == 0:
                    click.echo(f"Database dumped to {path}")
                else:
                    click.echo("pg_dump failed.", err=True)

            elif dialect == "sqlite":
                import shutil
                db_path = url.database
                if db_path and db_path != ":memory:":
                    shutil.copy2(db_path, path)
                    click.echo(f"SQLite database copied to {path}")
                else:
                    click.echo("Cannot dump an in-memory SQLite database.", err=True)

            else:
                click.echo(f"Unsupported dialect: {dialect}", err=True)

    cli.add_command(db_create)
    cli.add_command(db_fixtures)
    cli.add_command(db_recreate)
    cli.add_command(db_add_table)
    cli.add_command(db_migrate_cmd, name="db-migrate")
    cli.add_command(db_upgrade_cmd, name="db-upgrade")
    cli.add_command(db_downgrade_cmd, name="db-downgrade")
    cli.add_command(db_current_cmd, name="db-current")
    cli.add_command(db_history_cmd, name="db-history")
    cli.add_command(db_stamp_cmd, name="db-stamp")
    cli.add_command(db_dump)
    cli.add_command(edit_user)
    cli.add_command(run)
    cli.add_command(corpus_ingest)
    cli.add_command(corpus_import)
    cli.add_command(corpus_dump)
    cli.add_command(corpus_list)

    @cli.group()
    def translate():
        """Translation and localization commands."""
        pass

    @translate.command()
    def update():
        """Update all languages."""
        if os.system('pybabel extract -F babel.cfg -k _l -o messages.pot .'):
            raise RuntimeError('extract command failed')
        if os.system('pybabel update -i messages.pot -d translations'):
            raise RuntimeError('update command failed')
        os.remove('messages.pot')

    @translate.command()
    def compile():
        """Compile all languages."""
        if os.system('pybabel compile -d translations'):
            raise RuntimeError('compile command failed')

    @translate.command()
    @click.argument('lang')
    def init(lang):
        """Initialize a new language."""
        if os.system('pybabel extract -F babel.cfg -k _l -o messages.pot .'):
            raise RuntimeError('extract command failed')
        if os.system(
                'pybabel init -i messages.pot -d translations -l ' + lang):
            raise RuntimeError('init command failed')
        os.remove('messages.pot')

    return cli
