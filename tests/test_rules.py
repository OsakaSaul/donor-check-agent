import json
import os
import unittest
from unittest import mock

from donor_check import offline, tools
from donor_check.facts import Evidence, Fact, from_vet, render, VERDICT_WORDS
from donor_check.guard import unsupported


def vet(name):
    os.environ["DONOR_CHECK_OFFLINE"] = "1"
    return tools.from_state(tools.vet_nonprofit(name=name))


class Facts(unittest.TestCase):
    def test_every_fact_has_a_link(self):
        for n in ("Pencils of Promise", "American Breast Cancer Association", "American National Red Cross"):
            ev = vet(n)
            self.assertEqual(ev.status, "found")
            self.assertTrue(ev.facts)
            self.assertTrue(all(f.url.startswith("https://") for f in ev.facts), n)

    def test_service_verdict_label_is_not_passed_on(self):
        text = render(vet("Pencils of Promise"))
        self.assertNotIn("exempt_no_flags_found", text)
        self.assertNotIn("none of the checks run here raised a flag", text)

    def test_revoked_charity_shows_the_flag_with_its_record_link(self):
        ev = vet("American Breast Cancer Association")
        self.assertTrue(any(f.topic == "red_flag" and "revoked" in f.text for f in ev.facts))
        self.assertTrue(any("tax-exempt-organization-search-bulk-data-downloads" in f.url for f in ev.facts))

    def test_no_revocation_is_not_a_clearance(self):
        text = render(vet("Pencils of Promise"))
        self.assertIn("This is not a clearance", text)

    def test_what_was_not_checked_is_always_listed(self):
        text = render(vet("Pencils of Promise"))
        self.assertIn("Not checked:", text)
        self.assertIn("State charity registration", text)

    def test_a_fact_without_a_link_is_dropped(self):
        ev = from_vet("x", {"resolved": True, "organization": {"name": "X", "ein": "1", "page": "javascript:alert(1)"}, "irs_status": {}, "red_flags": [{"severity": "high", "flag": "bad", "url": None}]})
        self.assertEqual(ev.facts, [])

    def test_ambiguous_reads_out_nothing_about_any_candidate(self):
        ev = vet("red cross")
        self.assertEqual(ev.status, "ambiguous")
        self.assertEqual(ev.facts, [])
        self.assertIn("Which one do you mean", render(ev))

    def test_unknown_name_is_not_a_warning_and_not_an_all_clear(self):
        t = render(vet("Nonesuch Charity"))
        self.assertIn("not a warning sign", t)
        self.assertNotIn("all clear", t.lower())

    def test_a_search_that_did_not_run_says_not_checked(self):
        for resp in (None, {"error": "timeout"}, "garbage"):
            ev = from_vet("x", resp)
            self.assertEqual(ev.status, "not_checked")
            self.assertIn("not the same as nothing found", render(ev))
            self.assertNotIn("Nothing is filed", render(ev))

    def test_rendered_answers_never_contain_verdict_words(self):
        for n in ("Pencils of Promise", "American Breast Cancer Association", "American National Red Cross", "red cross", "Nonesuch Charity"):
            self.assertIsNone(VERDICT_WORDS.search(render(vet(n))), n)


class Guard(unittest.TestCase):
    def test_the_plain_report_always_passes_its_own_guard(self):
        for n in ("Pencils of Promise", "American Breast Cancer Association", "American National Red Cross", "red cross", "Nonesuch Charity"):
            ev = vet(n)
            self.assertEqual(unsupported(render(ev), ev), [], n)

    def test_rejects_verdicts_all_clears_foreign_links_and_invented_figures(self):
        ev = vet("Pencils of Promise")
        for bad in ("It is a trustworthy charity.", "Looks like a scam.", "All clear, nothing wrong.", "I recommend giving.", "See https://evil.example/x", "It had $99 million revenue.", "Rated 5 stars", ""):
            self.assertTrue(unsupported(bad, ev), bad)

    def test_a_figure_that_the_records_hold_passes(self):
        ev = vet("Pencils of Promise")
        self.assertEqual(unsupported("Revenue was $6.6 million and 82.3 percent went to programs.", ev), [])

    def test_not_checked_must_not_be_reported_as_nothing_found(self):
        ev = Evidence("x", "not_checked", not_checked=["did not run"])
        self.assertTrue(unsupported("Nothing was found for x.", ev))


class Tools(unittest.TestCase):
    def setUp(self):
        for k in ("DONOR_CHECK_OFFLINE", "FOXAPIS_API_KEY"):
            os.environ.pop(k, None)

    def test_no_key_means_not_checked_and_no_network_call(self):
        with mock.patch.object(tools, "_post") as post:
            out = tools.vet_nonprofit(name="Pencils of Promise")
        post.assert_not_called()
        self.assertEqual(out["status"], "not_checked")
        self.assertIn("No FoxAPIs key", out["not_checked"][0])

    def test_with_a_key_it_sends_the_snapshot_request_and_the_key_only_as_a_header(self):
        os.environ["FOXAPIS_API_KEY"] = "test-key-not-real"
        sample = offline.lookup(name="Pencils of Promise")
        with mock.patch.object(tools, "_post", return_value=json.dumps(sample)) as post:
            out = tools.vet_nonprofit(name="Pencils of Promise", state="NY")
        url, body, headers = post.call_args.args[:3]
        self.assertEqual(url, tools.API)
        self.assertEqual(body, {"mode": "snapshot", "name": "Pencils of Promise", "state": "NY"})
        self.assertEqual(headers, {"Authorization": "Bearer test-key-not-real"})
        self.assertEqual(out["status"], "found")
        self.assertNotIn("test-key-not-real", json.dumps(out))

    def test_a_network_failure_is_not_checked_not_nothing_found(self):
        os.environ["FOXAPIS_API_KEY"] = "k"
        with mock.patch.object(tools, "_post", side_effect=OSError("down")):
            out = tools.vet_nonprofit(name="Pencils of Promise")
        self.assertEqual(out["status"], "not_checked")

    def test_an_ein_is_sent_instead_of_a_name(self):
        os.environ["FOXAPIS_API_KEY"] = "k"
        with mock.patch.object(tools, "_post", return_value=json.dumps({"resolved": False})) as post:
            tools.vet_nonprofit(ein="26-3618722")
        self.assertEqual(post.call_args.args[1], {"mode": "snapshot", "ein": "26-3618722"})

    def test_free_layoff_search_counts_only_the_exact_name(self):
        rows = {"result": {"structuredContent": {"results": [
            {"name": "Acme Foundation", "date": "2026-01-01", "state": "CA", "link": "https://edd.ca.gov/a"},
            {"name": "Acme Foundation Partners", "date": "2026-01-02", "state": "CA", "link": "https://edd.ca.gov/b"}]}}}
        with mock.patch.object(tools, "_post", return_value=json.dumps(rows)):
            out = tools.staff_layoff_notices("Acme")
        self.assertEqual(out["status"], "found")
        self.assertEqual([n["link"] for n in out["notices"]], ["https://edd.ca.gov/a"])

    def test_free_layoff_search_limit_and_failure_say_not_checked(self):
        with mock.patch.object(tools, "_post", return_value=json.dumps({"result": {"structuredContent": {"limit_reached": True}}})):
            self.assertEqual(tools.staff_layoff_notices("Acme")["status"], "not_checked")
        with mock.patch.object(tools, "_post", side_effect=OSError):
            self.assertEqual(tools.staff_layoff_notices("Acme")["status"], "not_checked")


if __name__ == "__main__":
    unittest.main()
