"""Daemon-free checks for the deployed Compose file.

Run with: uv run python -m unittest discover -s tests/dev_services -v
Requires the Docker Compose CLI, but never starts containers or pulls images.
"""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROLE = Path(__file__).resolve().parents[2] / "roles" / "dev_services"


class ComposeConfigurationTest(unittest.TestCase):
    def compose(self, *args):
        # Eliminate operator environment overrides from these synthetic tests.
        env = {key: value for key, value in os.environ.items()
               if not key.startswith("COMPOSE_")}
        with tempfile.TemporaryDirectory() as directory:
            # An empty env file: provisioning supplies no private inputs.
            env_file = Path(directory) / ".env"
            env_file.write_text("")
            return subprocess.run(
                ["docker", "compose", "--env-file", str(env_file), "-f",
                 str(ROLE / "files" / "compose.yaml"), "config", *args],
                env=env, capture_output=True, text=True, check=False,
            )

    # PostgreSQL trusts every connection, so it must never listen beyond loopback.
    def test_only_core_services_publish_explicit_loopback_ports(self):
        result = self.compose("--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads(result.stdout)
        self.assertEqual(config["name"], "dev-services")
        self.assertEqual(set(config["services"]), {"postgres", "redis"})
        for name, port in (("postgres", 5432), ("redis", 6379)):
            service = config["services"][name]
            self.assertEqual(len(service["ports"]), 1)
            self.assertEqual(service["ports"][0]["host_ip"], "127.0.0.1")
            self.assertEqual(str(service["ports"][0]["published"]), str(port))
            self.assertEqual(service["ports"][0]["target"], port)
            self.assertNotIn("profiles", service)


if __name__ == "__main__":
    unittest.main()
