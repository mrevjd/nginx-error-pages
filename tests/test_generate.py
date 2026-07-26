import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import generate


class ParseRangesTest(unittest.TestCase):
    def test_a_range_includes_both_endpoints(self):
        self.assertEqual(generate.parse_ranges("300-303"), {300, 301, 302, 303})

    def test_ranges_and_bare_codes_combine(self):
        self.assertEqual(
            generate.parse_ranges("300-302,418,500-501"),
            {300, 301, 302, 418, 500, 501},
        )

    def test_surrounding_whitespace_is_tolerated(self):
        self.assertEqual(generate.parse_ranges(" 400 - 401 , 404 "), {400, 401, 404})

    def test_descending_range_is_rejected(self):
        with self.assertRaises(ValueError):
            generate.parse_ranges("500-400")

    def test_non_numeric_input_is_rejected(self):
        with self.assertRaises(ValueError):
            generate.parse_ranges("4xx")

    def test_empty_input_is_rejected(self):
        with self.assertRaises(ValueError):
            generate.parse_ranges("")


class ShouldGeneratePageTest(unittest.TestCase):
    def setUp(self):
        self.allowed = generate.parse_ranges("300-308,400-599")

    def test_ordinary_code_in_range_is_generated(self):
        self.assertTrue(generate.should_generate_page(404, self.allowed))

    def test_code_outside_the_ranges_is_skipped(self):
        self.assertFalse(generate.should_generate_page(200, self.allowed))

    def test_hand_maintained_teapot_is_never_overwritten(self):
        self.assertFalse(generate.should_generate_page(418, self.allowed))

    def test_hand_maintained_425_is_never_overwritten(self):
        self.assertFalse(generate.should_generate_page(425, self.allowed))


class ErrorPageDirectivesTest(unittest.TestCase):
    def setUp(self):
        self.allowed = generate.parse_ranges("300-308,400-599")

    def test_feed_code_gets_a_directive(self):
        lines = generate.error_page_directives({404}, self.allowed)
        self.assertIn("error_page 404 /404.html;", lines)

    def test_hand_maintained_425_gets_a_directive_despite_being_absent_from_the_feed(self):
        lines = generate.error_page_directives({404}, self.allowed)
        self.assertIn("error_page 425 /425.html;", lines)

    def test_304_is_excluded_because_the_response_carries_no_body(self):
        lines = generate.error_page_directives({303, 304}, self.allowed)
        self.assertIn("error_page 303 /303.html;", lines)
        self.assertNotIn("error_page 304 /304.html;", lines)

    def test_code_outside_the_ranges_is_excluded(self):
        lines = generate.error_page_directives({200, 404}, self.allowed)
        self.assertNotIn("error_page 200 /200.html;", lines)

    def test_hand_maintained_code_outside_the_ranges_is_excluded(self):
        lines = generate.error_page_directives({404}, generate.parse_ranges("500-599"))
        self.assertNotIn("error_page 425 /425.html;", lines)

    def test_directives_are_emitted_in_ascending_order(self):
        lines = generate.error_page_directives({500, 404, 302}, self.allowed)
        self.assertEqual(lines, sorted(lines, key=lambda line: int(line.split()[1])))


class MainTest(unittest.TestCase):
    def test_invalid_ranges_exit_with_a_usage_error_not_a_traceback(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as raised:
                generate.main(["--ranges", "500-400"])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("counts down", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
