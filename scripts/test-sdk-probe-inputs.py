"""Portable synthetic and negative tests for the optional offline SDK probe.

Run with the dependencies in requirements-docs.txt. No private fixtures,
backend checkout or existing temp directory is required. One minimal SDK is
generated locally; every endpoint call uses MockTransport.
"""
from __future__ import annotations

from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

SCRIPT = Path(__file__).with_name("test-openapi-sdk-python.py")
MODULE_SPEC = importlib.util.spec_from_file_location("offline_sdk_probe", SCRIPT)
PROBE = importlib.util.module_from_spec(MODULE_SPEC)
MODULE_SPEC.loader.exec_module(PROBE)

MINIMAL_SPEC = {
    "openapi": "3.1.0",
    "info": {"title": "Offline Probe", "version": "1.0.0"},
    "paths": {
        "/probe/{item_id}": {
            "post": {
                "operationId": "echoProbe",
                "parameters": [{"name": "item_id", "in": "path", "required": True,
                                "schema": {"type": "string"}}],
                "requestBody": {"required": True, "content": {"application/json": {
                    "schema": {"type": "object", "required": ["message"],
                               "properties": {"message": {"type": "string"}}}
                }}},
                "responses": {"200": {"description": "Success", "content": {
                    "application/json": {"schema": {
                        "type": "object", "required": ["message"],
                        "properties": {"message": {"type": "string"}},
                        "additionalProperties": True,
                    }}
                }}},
            }
        }
    },
}
CASE = {"name": "synthetic_success", "method": "POST", "path": "/probe/{item_id}",
        "request_body": {"message": "synthetic request"}, "response": {"message": "ok"}}


class FixtureInputTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="adp-sdk-probe-test-")
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)

    def write_json(self, document, name="fixtures.json"):
        path = self.folder / name
        path.write_text(json.dumps(document), encoding="utf-8")
        return path

    def invoke(self, *arguments):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *map(str, arguments)],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )

    def test_cli_requires_explicit_fixtures(self):
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--fixtures", result.stderr)

    def test_cli_missing_fixture_file_fails(self):
        result = self.invoke("--fixtures", self.folder / "missing.json")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("readable JSON", result.stderr)

    def test_cli_empty_fixture_cases_fail(self):
        result = self.invoke("--fixtures", self.write_json({"cases": []}))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("nonempty cases", result.stderr)

    def test_cli_unmatched_fixture_fails_before_generation(self):
        fixture = {**CASE, "path": "/not-a-current-operation"}
        output = self.folder / "must-not-be-created"
        result = self.invoke("--fixtures", self.write_json({"cases": [fixture]}),
                             "--output", output, "--generate")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No fixture matches", result.stderr)
        self.assertFalse(output.exists())

    def test_cli_require_fixtures_uses_paths_not_claimed_operation_ids(self):
        fake_coverage = [{**CASE, "name": f"operation-{number}",
                          "path": "/not-a-current-operation", "operation_id": f"operation{number}"}
                         for number in range(48)]
        result = self.invoke("--fixtures", self.write_json({"cases": fake_coverage}),
                             "--require-fixtures")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("matched 0", result.stderr)

    def test_malformed_json_and_duplicate_names_rejected(self):
        malformed = self.folder / "malformed.json"
        malformed.write_text("{", encoding="utf-8")
        with self.assertRaises(PROBE.FixtureInputError):
            PROBE.read_fixtures(malformed)
        duplicates = self.write_json({"cases": [CASE, CASE]})
        with self.assertRaises(PROBE.FixtureInputError):
            PROBE.read_fixtures(duplicates)

    def test_coverage_accepts_every_actual_operation(self):
        PROBE.require_coverage(MINIMAL_SPEC, [CASE])
        self.assertEqual(PROBE.matching_fixtures(MINIMAL_SPEC, [CASE]), [CASE])


class SyntheticSdkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="adp-sdk-synthetic-")
        cls.folder = Path(cls.temporary.name)
        cls.spec_path = cls.folder / "minimal.yaml"
        cls.spec_path.write_text(yaml.safe_dump(MINIMAL_SPEC), encoding="utf-8")
        cls.output = cls.folder / "sdk"
        cls.initial = PROBE.run(cls.spec_path, cls.output, [CASE], generate=True)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_external_spec_path_and_synthetic_round_trip(self):
        self.assertEqual(self.initial["failures"], [])
        self.assertEqual(len(self.initial["runtime_cases"]), 1)
        self.assertEqual(self.initial["operations"], 1)
        self.assertEqual(self.initial["spec"], str(self.spec_path.resolve()))

    def test_transport_never_opens_a_socket(self):
        with patch.object(socket, "create_connection", side_effect=AssertionError("Network forbidden")) as network:
            result = PROBE.run(self.spec_path, self.output, [CASE], generate=False)
        self.assertEqual(result["failures"], [])
        network.assert_not_called()

    def test_parser_and_request_errors_do_not_dump_private_values(self):
        secret = "PRIVATE-FIXTURE-MARKER-https://private.invalid/document"
        response_error = {**deepcopy(CASE), "name": "response_parse_failure",
                          "response": {"private": secret}}
        request_error = {**deepcopy(CASE), "name": "request_parse_failure",
                         "request_body": {"private": secret}}
        captured = io.StringIO()
        with patch("sys.stdout", captured), patch("sys.stderr", captured):
            result = PROBE.run(self.spec_path, self.output, [response_error, request_error], generate=False)
        self.assertEqual(len(result["failures"]), 2)
        self.assertEqual(result["runtime_cases"], [])
        self.assertTrue(all(set(failure) == {"case", "error_type"} for failure in result["failures"]))
        self.assertNotIn(secret, json.dumps(result) + captured.getvalue())

    def test_run_rejects_unmatched_fixture_instead_of_zero_case_success(self):
        with self.assertRaises(PROBE.FixtureInputError):
            PROBE.run(self.spec_path, self.output, [{**CASE, "path": "/unmatched"}], generate=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
