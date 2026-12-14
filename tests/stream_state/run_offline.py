"""Run a unittest selection or pytest arguments with outbound socket connections blocked."""

import argparse
import json
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("pytest_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    destination = args.result.resolve()
    if Path("/homeassistant") in destination.parents:
        parser.error("Write test evidence only to a disposable directory outside /homeassistant")
    attempts = []

    def denied(*_args, **_kwargs):
        attempts.append("blocked outbound connection")
        raise OSError("Outbound network forbidden in offline regressions")

    with (
        patch.object(socket.socket, "connect", denied),
        patch.object(socket.socket, "connect_ex", denied),
    ):
        if args.suite:
            suite = unittest.TestLoader().discover(str(args.suite), pattern="test*.py")
            bootstrap = len(attempts)
            result = unittest.TextTestRunner(verbosity=2).run(suite)
            status = 0 if result.wasSuccessful() else 1
            proof = {
                "tests": result.testsRun,
                "failures": len(result.failures),
                "errors": len(result.errors),
                "skips": len(result.skipped),
            }
        else:
            import pytest

            class Guard:
                def pytest_sessionstart(self, session):
                    self.bootstrap = len(attempts)

            guard = Guard()
            selection = args.pytest_args
            if selection[:1] == ["--"]:
                selection = selection[1:]
            status = int(pytest.main(selection, plugins=[guard]))
            bootstrap = getattr(guard, "bootstrap", len(attempts))
            proof = {"selection": selection}
        proof.update({
            "exit_code": status,
            "blocked_import_socket_probes": bootstrap,
            "test_network_attempts": len(attempts) - bootstrap,
        })
    if proof["test_network_attempts"]:
        status = 1
        proof["exit_code"] = status
    destination.write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps(proof))
    return status


if __name__ == "__main__":
    sys.exit(main())
