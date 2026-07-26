import contextlib
import io
import sys
import unittest
from pathlib import Path

import requests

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


class NumericCodesTest(unittest.TestCase):
    def test_class_entries_are_dropped_and_keys_become_ints(self):
        document = {
            "4xx": {"code": "4xx", "message": "Client Error", "description": "..."},
            "404": {"code": 404, "message": "Not Found", "description": "..."},
        }
        self.assertEqual(generate.numeric_codes(document), {404: document["404"]})


class DescribeChangesTest(unittest.TestCase):
    def setUp(self):
        self.local = {
            "404": {"code": 404, "message": "Not Found", "description": "old wording"}
        }

    def test_identical_documents_report_nothing(self):
        changes = generate.describe_changes(self.local, dict(self.local))
        self.assertEqual(changes, {"added": [], "removed": [], "changed": []})

    def test_code_new_upstream_is_reported_as_added(self):
        upstream = dict(self.local)
        upstream["425"] = {"code": 425, "message": "Too Early", "description": "..."}
        self.assertEqual(generate.describe_changes(self.local, upstream)["added"], ["425"])

    def test_code_dropped_upstream_is_reported_as_removed(self):
        self.assertEqual(generate.describe_changes(self.local, {})["removed"], ["404"])

    def test_reworded_entry_is_reported_as_changed(self):
        upstream = {
            "404": {"code": 404, "message": "Not Found", "description": "new wording"}
        }
        self.assertEqual(generate.describe_changes(self.local, upstream)["changed"], ["404"])

    def test_renamed_entry_is_reported_as_changed(self):
        upstream = {
            "404": {"code": 404, "message": "Gone Fishing", "description": "old wording"}
        }
        self.assertEqual(generate.describe_changes(self.local, upstream)["changed"], ["404"])

    def test_each_list_is_sorted(self):
        local = {"500": {"a": 1}, "404": {"a": 1}}
        upstream = {"502": {"a": 1}, "400": {"a": 1}}
        changes = generate.describe_changes(local, upstream)
        self.assertEqual(changes["added"], ["400", "502"])
        self.assertEqual(changes["removed"], ["404", "500"])


class ReportUpstreamChangesTest(unittest.TestCase):
    def setUp(self):
        self.document = {"404": {"code": 404, "message": "Not Found", "description": "x"}}
        self.original_fetch = generate.fetch_document
        self.addCleanup(setattr, generate, "fetch_document", self.original_fetch)

    def test_an_unreachable_upstream_warns_instead_of_failing_the_build(self):
        def unreachable(url=None):
            raise requests.ConnectionError("Network is unreachable")

        generate.fetch_document = unreachable
        stream = io.StringIO()

        generate.report_upstream_changes(self.document, stream=stream)

        self.assertIn("could not check", stream.getvalue())

    def test_a_changed_upstream_names_the_codes_and_the_refresh_command(self):
        upstream = dict(self.document)
        upstream["425"] = {"code": 425, "message": "Too Early", "description": "y"}
        generate.fetch_document = lambda url=None: (b"", upstream)
        stream = io.StringIO()

        generate.report_upstream_changes(self.document, stream=stream)

        output = stream.getvalue()
        self.assertIn("425", output)
        self.assertIn("make refresh", output)

    def test_an_unchanged_upstream_stays_quiet(self):
        generate.fetch_document = lambda url=None: (b"", dict(self.document))
        stream = io.StringIO()

        generate.report_upstream_changes(self.document, stream=stream)

        self.assertEqual(stream.getvalue(), "")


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
