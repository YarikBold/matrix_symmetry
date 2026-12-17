import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src import crm_client


class CrmSyncTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.directory = root / "exchange"
        self.directory.mkdir()
        self.log = root / "crm_sync.log"
        self.db = root / "test_crm.sqlite"
        self.config = dict(project_api_url="http://127.0.0.1:8053",
                           exchange_directory=self.directory, emulator_database=self.db, log_path=self.log)
        self.check = dict(id=5, title="Проверка матрицы",
                          created_at="2026-12-17T19:00:00+00:00", size=2,
                          symmetric=False, matrix=[[1, 2], [3, 4]])
        self.key = "matrix_symmetry:check:5"

    def send(self):
        return crm_client.run_action(self.config, "send", 5)

    def statuses(self):
        return [json.loads(line)["status"] for line in self.log.read_text(encoding="utf-8").splitlines()]

    def test_create_preserves_false_and_business_fields(self):
        receipt = dict(status="created", external_id=self.key)
        with patch.object(crm_client.http.client, "HTTPConnection") as transport, patch.object(
            crm_client, "process_exchange", return_value=receipt
        ) as process:
            server = transport.return_value
            server.getresponse.return_value.status = 200
            server.getresponse.return_value.read.return_value = json.dumps(self.check).encode("utf-8")
            self.assertEqual(self.send()["status"], "created")
            server.request.assert_called_once_with("GET", "/api/checks/5", headers={"Accept": "application/json"})
            server.close.assert_called_once_with()
        file, database = process.call_args.args
        self.assertEqual(Path(database), self.db)
        self.assertEqual(Path(file).resolve().parent, self.directory.resolve())
        data = json.loads(Path(file).read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["operation"], "create_card")
        self.assertEqual(data["external_id"], self.key)
        self.assertEqual(data["card"]["source_id"], 5)
        self.assertIs(data["card"]["symmetric"], False)
        for field in ("title", "created_at", "size", "matrix"):
            self.assertEqual(data["card"][field], self.check[field])

    def test_repeat_uses_same_external_id(self):
        keys = []

        def accept(file, database):
            packet = json.loads(Path(file).read_text(encoding="utf-8"))
            keys.append(packet["external_id"])
            return dict(status="created" if len(keys) == 1 else "skipped_duplicate",
                        external_id=keys[-1])

        with patch.object(crm_client, "fetch_check", return_value=self.check), patch.object(
            crm_client, "process_exchange", side_effect=accept
        ):
            self.assertEqual(self.send()["status"], "created")
            self.assertEqual(self.send()["status"], "skipped_duplicate")
        self.assertEqual(keys, [self.key, self.key])

    def test_source_404_does_not_create_exchange_file(self):
        with patch.object(crm_client.http.client, "HTTPConnection") as transport, patch.object(
            crm_client, "process_exchange"
        ) as process:
            server = transport.return_value
            server.getresponse.return_value.status = 404
            with self.assertRaisesRegex(ValueError, "HTTP 404"):
                self.send()
            server.close.assert_called_once_with()
        process.assert_not_called()
        self.assertFalse(list(self.directory.glob("*.json")))
        self.assertEqual(self.statuses(), ["error"])

    def test_invalid_source_record_does_not_call_receiver(self):
        bad = dict(self.check, symmetric="false")
        with patch.object(crm_client, "fetch_check", return_value=bad), patch.object(
            crm_client, "process_exchange"
        ) as process:
            with self.assertRaises(ValueError):
                self.send()
        process.assert_not_called()
        self.assertFalse(list(self.directory.glob("*.json")))
        self.assertEqual(self.statuses(), ["error"])

    def test_receiver_error_is_not_reported_as_success(self):
        with patch.object(crm_client, "fetch_check", return_value=self.check), patch.object(
            crm_client, "process_exchange", side_effect=OSError("Приёмник недоступен")
        ) as process:
            with self.assertRaises(OSError):
                self.send()
        process.assert_called_once()
        self.assertEqual(self.statuses(), ["error"])
