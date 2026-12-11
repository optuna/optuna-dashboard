from __future__ import annotations

from pathlib import Path
import tempfile
from unittest import mock
from unittest import TestCase
import warnings

from optuna.exceptions import ExperimentalWarning
import optuna.storages
from optuna.storages import JournalStorage
from optuna.storages import RDBStorage
from optuna_dashboard._storage_url import get_storage
import sqlalchemy.exc


try:
    from optuna.storages.journal import JournalFileBackend
except ImportError:
    from optuna.storages import JournalFileStorage as JournalFileBackend


class GetStorageTestCase(TestCase):
    def setUp(self) -> None:
        optuna.logging.set_verbosity(optuna.logging.ERROR)
        warnings.simplefilter("ignore", category=ExperimentalWarning)

    def test_get_rdb_storage_valid(self) -> None:
        with tempfile.NamedTemporaryFile() as file:
            sqlite_url = f"sqlite:///{file.name}"
            RDBStorage(sqlite_url)  # Create SQLite3 file

            self.assertIsInstance(get_storage(sqlite_url), RDBStorage)
            self.assertIsInstance(get_storage(sqlite_url, storage_class="RDBStorage"), RDBStorage)

        # Return it when given RDBStorage
        with tempfile.NamedTemporaryFile() as file:
            storage = optuna.storages.RDBStorage(f"sqlite:///{file.name}")
            assert isinstance(get_storage(storage), RDBStorage)

    def test_get_rdb_storage_invalid(self) -> None:
        # Unmatched storage class
        with tempfile.NamedTemporaryFile() as file:
            sqlite_url = f"sqlite:///{file.name}"
            RDBStorage(sqlite_url)  # Create SQLite3 file

            with self.assertRaises(sqlalchemy.exc.ArgumentError):
                get_storage(file.name, storage_class="RDBStorage")

    def test_get_journal_file_storage_valid(self) -> None:
        with tempfile.NamedTemporaryFile() as file:
            storage = get_storage(file.name)
            assert isinstance(storage, JournalStorage)
            self.assertIsInstance(storage._backend, JournalFileBackend)

        with tempfile.NamedTemporaryFile() as file:
            storage = get_storage(file.name, storage_class="JournalFileStorage")
            assert isinstance(storage, JournalStorage)
            self.assertIsInstance(storage._backend, JournalFileBackend)

        with tempfile.NamedTemporaryFile() as file:
            storage = get_storage(file.name, storage_class="JournalFileStorage")
            assert isinstance(storage, JournalStorage)
            self.assertIsInstance(storage._backend, JournalFileBackend)

    def test_get_journal_file_storage_with_redis_prefix(self) -> None:
        with tempfile.NamedTemporaryFile(dir=".", prefix="redis-trials-") as file:
            storage = get_storage(Path(file.name).name)
            self.assertIsInstance(storage, JournalStorage)

    def test_guess_redis_urls(self) -> None:
        for url in ("redis://localhost:6379", "rediss://localhost:6379"):
            with self.subTest(url=url), mock.patch(
                "optuna_dashboard._storage_url.get_journal_redis_storage"
            ) as redis_backend:
                self.assertIs(get_storage(url), redis_backend.return_value)
                redis_backend.assert_called_once_with(url)

    def test_get_journal_file_storage_invalid(self) -> None:
        with tempfile.NamedTemporaryFile() as file:
            with self.assertRaises(FileNotFoundError):
                get_storage(f"sqlite:///{file.name}", storage_class="JournalFileStorage")
