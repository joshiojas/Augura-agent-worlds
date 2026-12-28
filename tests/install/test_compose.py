"""The list of containers: closed where it says it is closed, and what the script fills in arrives."""

import contextlib
import io
import re
import unittest

import yaml

from worlds import compose


def read(**chosen) -> dict:
    return yaml.safe_load(compose.text(**chosen))


class EveryContainer(unittest.TestCase):
    def setUp(self):
        self.services = read(claude=True, way=True)["services"]

    def test_who_is_there(self):
        self.assertEqual({"world", "openclaw", "rooms"}, set(read()["services"]))
        self.assertEqual({"world", "openclaw", "rooms", "way"}, set(self.services))

    def test_is_locked(self):
        for name, service in self.services.items():
            with self.subTest(name):
                self.assertIs(True, service["read_only"])
                self.assertEqual(["ALL"], service["cap_drop"])
                self.assertEqual(["no-new-privileges:true"], service["security_opt"])
                self.assertEqual("unless-stopped", service["restart"])
                self.assertNotIn("privileged", service)

    def test_has_limits(self):
        for name, service in self.services.items():
            with self.subTest(name):
                self.assertRegex(service["mem_limit"], r"^\d+[mg]$")
                self.assertLessEqual(service["pids_limit"], 512)
                self.assertEqual({"max-size": "5m", "max-file": "2"}, service["logging"]["options"])

    def test_only_the_rooms_have_rights_and_only_two(self):
        rights = {name: service.get("cap_add") for name, service in self.services.items() if service.get("cap_add")}
        self.assertEqual({"rooms": ["SETGID", "SETUID"]}, rights)
        for name in ("world", "openclaw", "way"):
            self.assertEqual("1000:1000", self.services[name]["user"])

    def test_nobody_gets_a_folder_of_the_computer_or_docker_itself(self):
        for name, service in self.services.items():
            for volume in service["volumes"]:
                self.assertRegex(volume, r"^(world|claw|rooms|wire):/\w+$", name)

    def test_only_world_has_the_keys_and_the_ledger(self):
        having = [name for name, service in self.services.items() if "world:/world" in service["volumes"]]
        self.assertEqual(["world"], having)


class Networks(unittest.TestCase):
    def test_only_the_page_is_published_and_only_on_this_computer(self):
        for name, service in read(claude=True, way=True)["services"].items():
            for port in service.get("ports", []):
                self.assertEqual("world", name)
                self.assertEqual("127.0.0.1:${AW_PORT:-8717}:8717", port)

    def test_openclaw_is_shut_in(self):
        self.assertEqual(["think"], read()["services"]["openclaw"]["networks"])
        think = read()["networks"]["think"]
        self.assertIs(True, think["internal"])
        # Without this a container could open services of the computer that listen on all addresses
        self.assertEqual("isolated", think["driver_opts"]["com.docker.network.bridge.gateway_mode_ipv4"])

    def test_with_claude_code_openclaw_gets_out(self):
        self.assertEqual(["front", "think"], read(claude=True)["services"]["openclaw"]["networks"])

    def test_the_rooms_have_no_network(self):
        rooms = read(claude=True, way=True)["services"]["rooms"]
        self.assertEqual("none", rooms["network_mode"])
        self.assertNotIn("networks", rooms)

    def test_the_way_shares_only_the_socket(self):
        way = read(way=True)["services"]["way"]
        self.assertEqual("host", way["network_mode"])
        self.assertEqual(["wire:/wire"], way["volumes"])


class FromTheScript(unittest.TestCase):
    def test_ollama(self):
        self.assertIn("host.docker.internal:11434", read()["services"]["world"]["environment"]["AW_OLLAMA"])
        self.assertIn("unix:/wire/ollama.sock", read(way=True)["services"]["world"]["environment"]["AW_OLLAMA"])

    def test_images_have_to_be_named(self):
        for service in read(way=True)["services"].values():
            self.assertRegex(service["image"], r"^\$\{AW_IMAGE_(WORLD|OPENCLAW|ROOMS):\?\}$")

    def test_command_line(self):
        both = {"claude": True, "way": True}
        for words, chosen in (([], {}), (["--claude"], {"claude": True}), (["--claude", "--way"], both)):
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                self.assertEqual(0, compose.main(words))
            self.assertEqual(compose.text(**chosen), said.getvalue())

    def test_nothing_unfinished_is_left_in_it(self):
        self.assertIsNone(re.search(r"\b(OLLAMA\}|NETWORKS|DEPENDS)\b", compose.text(claude=True, way=True)))


if __name__ == "__main__":
    unittest.main()
