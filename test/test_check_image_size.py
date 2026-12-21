"""Unit tests for the AMD64 image size budget helper."""

from pathlib import Path
import runpy
import unittest

size_check = runpy.run_path(str(Path(__file__).with_name("check-image-size.py")))
parse_inspect_output = size_check["parse_inspect_output"]
check_measurement = size_check["check_measurement"]
BUDGET_BYTES = size_check["BUDGET_BYTES"]
BUDGET_MIB = size_check["BUDGET_MIB"]


class ImageSizeBudgetTests(unittest.TestCase):
    def test_budget_is_documented_400_mib(self):
        self.assertEqual(BUDGET_MIB, 400)
        self.assertEqual(BUDGET_BYTES, 400 * 1024 * 1024)

    def test_parse_valid_inspect_output(self):
        self.assertEqual(
            parse_inspect_output("linux amd64 345678901\n"),
            ("linux", "amd64", 345678901),
        )

    def test_parse_rejects_malformed_output(self):
        for output in ("", "\n", "linux amd64", "linux amd64 size", "linux amd64 1\nlinux amd64 2\n"):
            with self.subTest(output=output):
                with self.assertRaisesRegex(ValueError, "inspect|size"):
                    parse_inspect_output(output)

    def test_accepts_size_at_or_below_budget(self):
        message = check_measurement("linux", "amd64", BUDGET_BYTES)
        self.assertIn("PASS linux/amd64 image size", message)
        self.assertIn("<= budget", message)
        self.assertIn("400 MiB", message)
        check_measurement("linux", "amd64", 1)

    def test_rejects_over_budget_size(self):
        with self.assertRaisesRegex(ValueError, "exceeds budget"):
            check_measurement("linux", "amd64", BUDGET_BYTES + 1)

    def test_rejects_wrong_platform_or_invalid_size(self):
        for os_name, architecture in (("linux", "arm64"), ("windows", "amd64")):
            with self.subTest(os_name=os_name, architecture=architecture):
                with self.assertRaisesRegex(ValueError, "expected linux/amd64"):
                    check_measurement(os_name, architecture, 1024)
        for size in (0, -1, True, "1024", None):
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError, "invalid image size"):
                    check_measurement("linux", "amd64", size)
        for budget in (0, -1, True, "1024", None):
            with self.subTest(budget=budget):
                with self.assertRaisesRegex(ValueError, "invalid size budget"):
                    check_measurement("linux", "amd64", 1024, budget=budget)


if __name__ == "__main__":
    unittest.main()
