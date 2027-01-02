""" Database and corpus commands of manage.py """
import os
import shutil
from unittest import TestCase, mock

from click.testing import CliRunner

from app import db, create_app
from app.cli import DEFAULT_FILENAMES, make_cli
from app.models import Corpus, Role, User
from tests.conftest import teardown_db


TOKENS = "form\tlemma\tPOS\tmorph\nDe\tde\tPRE\t_\nseint\tsaint\tADJ\t_\n"


class TestCommands(TestCase):

    def setUp(self):
        self.app = create_app("test")
        with self.app.app_context():
            teardown_db()
            db.create_all()
            Role.add_default_roles()
            db.session.commit()
            self.cli = make_cli()
        self.runner = CliRunner()

    def tearDown(self):
        with self.app.app_context():
            teardown_db()

    def invoke(self, *commands):
        result = self.runner.invoke(self.cli, ["--config", "test", *commands])
        self.assertEqual(result.exit_code, 0, f"{result.output}\n{result.exception!r}")
        return result.output

    def write(self, name, content):
        with open(name, "w") as f:
            f.write(content)

    def test_a_directory_is_imported_listed_and_dumped(self):
        with self.runner.isolated_filesystem():
            os.mkdir("source")
            self.write(os.path.join("source", DEFAULT_FILENAMES["tokens"]), TOKENS)
            self.write(os.path.join("source", DEFAULT_FILENAMES["lemma"]), "de\nsaint\tholy\n")
            self.write(os.path.join("source", DEFAULT_FILENAMES["POS"]), "PRE,ADJ")
            self.write(os.path.join("source", DEFAULT_FILENAMES["morph"]), "label\treadable\n_\tnone\n")
            output = self.invoke("corpus-from-dir", "Imported", "--path", "source")
            self.assertIn("Corpus 'Imported' (ID : 1) created", output)
            self.assertIn("1\t| Imported", self.invoke("corpus-list"))

            self.invoke("corpus-dump", "1", "--path", "dump")
            dumped = {}
            for key, filename in DEFAULT_FILENAMES.items():
                with open(os.path.join("dump", filename)) as f:
                    dumped[key] = f.read()
            self.assertIn("seint\tsaint\tADJ", dumped["tokens"])
            self.assertIn("saint\tholy", dumped["lemma"])
            self.assertIn("ADJ", dumped["POS"])
            self.assertIn("_\tnone", dumped["morph"])

            # What is dumped can be imported again
            self.assertIn("created", self.invoke("corpus-from-dir", "Again", "--path", "dump"))

    def test_import_errors_are_told(self):
        with self.runner.isolated_filesystem():
            os.mkdir("empty")
            self.assertIn("Corpus not found", self.invoke("corpus-from-dir", "x", "--path", "empty"))
            self.assertIn("Corpus not found", self.invoke("corpus-dump", "999", "--path", "dump"))
            self.write(os.path.join("empty", DEFAULT_FILENAMES["tokens"]), TOKENS)

    def test_a_file_is_imported_with_its_lists(self):
        with self.runner.isolated_filesystem():
            self.write("tokens.tsv", TOKENS)
            self.write("lemma.txt", "de\nsaint\n")
            self.write("POS.txt", "PRE,ADJ")
            output = self.invoke("corpus-from-file", "FromFile", "--corpus", "tokens.tsv",
                                 "--lemma", "lemma.txt", "--POS", "POS.txt", "--left", "1", "--right", "1")
            self.assertIn("FromFile with 2 tokens", output)
        with self.app.app_context():
            corpus = Corpus.query.one()
            self.assertEqual(len(corpus.get_allowed_values("lemma").all()), 2)

    def test_the_database_is_copied(self):
        with self.app.app_context():
            if db.engine.dialect.name != "sqlite":
                self.skipTest("PostgreSQL is dumped with pg_dump")
        with self.runner.isolated_filesystem():
            self.assertIn("copied", self.invoke("db-dump", "copy.sqlite"))
            self.assertGreater(os.path.getsize("copy.sqlite"), 0)

    def test_postgresql_is_dumped_with_pg_dump(self):
        with self.app.app_context():
            if db.engine.dialect.name != "postgresql":
                self.skipTest("SQLite is copied")
            password = db.engine.url.password
        with mock.patch("app.cli.subprocess.run") as run:
            run.return_value.returncode = 0
            self.assertIn("dumped to", self.invoke("db-dump", "backup"))
            command, env = run.call_args.args[0], run.call_args.kwargs["env"]
            self.assertEqual(command[:2], ["pg_dump", "--format=custom"])
            # The password is not on the command line, where other users of the machine would see it
            self.assertEqual(env.get("PGPASSWORD"), password or env.get("PGPASSWORD"))
            self.assertFalse(any(part.startswith("postgresql") for part in command))
            run.return_value.returncode = 1
            self.assertIn("pg_dump failed", self.invoke("db-dump", "backup"))

    def test_translation_commands(self):
        with mock.patch("app.cli.os.system", return_value=0) as system, mock.patch("app.cli.os.remove"):
            self.invoke("translate", "compile")
            self.invoke("translate", "update")
            self.invoke("translate", "init", "de")
        commands = [call.args[0].split()[1] for call in system.call_args_list]
        self.assertEqual(commands, ["compile", "extract", "update", "extract", "init"])

    def test_a_failing_translation_command_fails(self):
        for command in (("compile",), ("update",), ("init", "de")):
            with mock.patch("app.cli.os.system", return_value=1):
                result = self.runner.invoke(self.cli, ["--config", "test", "translate", *command])
            self.assertIsInstance(result.exception, RuntimeError, command)
