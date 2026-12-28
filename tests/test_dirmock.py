"""
Who tests the test[ing apparatus]~ers~?
"""

from pathlib import Path
from unittest import TestCase

from dirmock import DirMock, RealPath

TEST_TREE = {
    "meep": "moop",
    "lumberjack": {"im": "ok", "sleep": "all night", "work": "all day"},
    "I": {"eat": {"my": "food"}},
}


class TestAbsolute(TestCase):
    def setUp(self):
        self._mocked_dir = self.enterContext(
            DirMock("/etc/some/absolute", TEST_TREE)
        )

    def test_simple_queries(self):
        with self.subTest("exists"):
            self.assertTrue(Path("/etc/some/absolute").exists())
        with self.subTest("is dir"):
            self.assertTrue(Path("/etc/some/absolute").is_dir())
        with self.subTest("is file"):
            self.assertTrue(Path("/etc/some/absolute/meep").is_file())
        for mocked_dir in ["/etc/some/absolute", "/etc/some/absolute/I"]:
            with (
                self.subTest("dir fails to read text"),
                self.assertRaises(IsADirectoryError),
            ):
                Path(".").read_text()

    def test_contents(self):
        with self.subTest("string file contents"):
            self.assertEqual(
                Path("/etc/some/absolute/meep").read_text(), "moop"
            )

    def test_subdir(self):
        with self.subTest("subdir is dir"):
            self.assertTrue(Path("/etc/some/absolute/I").is_dir())
            with self.subTest("subsubdir is dir)"):
                self.assertTrue(Path("/etc/some/absolute/I/eat").is_dir())
        with self.subTest("subdir text contents"):
            self.assertEqual(
                Path("/etc/some/absolute/lumberjack/im").read_text(), "ok"
            )


class TestRelative(TestCase):
    def setUp(self):
        self.relative_location = RealPath(
            "/home/me_myself/src/fully_automated_luxury_anarchism_implementation"
        )
        self._mocked_dir = self.enterContext(
            DirMock(".", TEST_TREE, relative_location=self.relative_location)
        )

    def test_simple_queries(self):
        # These first two would pass even if the mock didn't apply, but
        # just to catch other issues
        with self.subTest("exists"):
            self.assertTrue(Path(".").exists())
        with self.subTest("is dir"):
            self.assertTrue(Path(".").is_dir())
        with self.subTest("is file"):
            self.assertTrue(Path("./meep").is_file())
        for mocked_dir in [".", "./I"]:
            with (
                self.subTest("dir fails to read text"),
                self.assertRaises(IsADirectoryError),
            ):
                Path(".").read_text()

    def test_contents(self):
        with self.subTest("string file contents"):
            self.assertEqual(Path("./meep").read_text(), "moop")

    def test_subdir(self):
        with self.subTest("subdir is dir"):
            self.assertTrue(Path("./I").is_dir())
            with self.subTest("subsubdir is dir)"):
                self.assertTrue(Path("./I/eat").is_dir())
        with self.subTest("subdir text contents"):
            self.assertEqual(Path("./lumberjack/im").read_text(), "ok")

    def test_relative_with_absolute_path(self):

        with self.subTest("absolute path of relative path"):
            with self.subTest("relative root"):
                self.assertEqual(Path(".").absolute(), self.relative_location)
            with self.subTest("relative subpath"):
                self.assertEqual(
                    Path("./I").absolute(), self.relative_location.joinpath("I")
                )
