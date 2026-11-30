"""§7.1 — canonicalization (v2 current, v1 frozen) on the fixture cases, the resolver, `--canonical-only` and its schema."""
from __future__ import annotations

import json
import os
import unittest

from _helpers import BIN, FIX, assert_same_keys, expected_shapes, read_json, run_cli

from capture import resolve as R


class CanonicalFixture(unittest.TestCase):
    cases = read_json(os.path.join(FIX, "canonical.json"))

    def test_fixture_size(self):
        self.assertGreaterEqual(len(self.cases), 30)

    def test_every_case(self):
        for case in self.cases:
            url = case["url"]
            if "error" in case:
                with self.assertRaises(R.InvalidURL, msg=case["note"]):
                    R.canonicalize(url)
                continue
            res = R.resolve(url)
            self.assertEqual(res.canonical.url, case["canonical_url"], case["note"])
            self.assertEqual(res.kind, case["kind"], case["note"])
            self.assertEqual(res.requested_version, case["requested_version"], case["note"])
            self.assertEqual(res.canonical.version, R.VERSION)

    def test_canonical_is_idempotent(self):
        for case in self.cases:
            if "error" in case:
                continue
            once = R.canonicalize(case["url"]).url
            self.assertEqual(R.canonicalize(once).url, once, case["note"])


class Rules(unittest.TestCase):
    def test_version_constant(self):
        """v3 is current; v1 and v2 stay callable and frozen — a share-tagged X URL keeps its `s` under v1 (a
        replay of a v1 receipt binds the same key it always had), loses it under v2; an unknown version is refused."""
        self.assertEqual(R.VERSION, 3)
        self.assertEqual(R.VERSIONS, (1, 2, 3))
        with self.assertRaises(ValueError):
            R.canonicalize("https://example.com/", version=4)
        self.assertEqual(R.canonicalize("https://example.com/", version=1).url, "https://example.com/")
        v1 = R.canonicalize("https://x.com/u/status/1?s=20&utm_source=m", version=1)
        self.assertEqual((v1.url, v1.version, v1.dropped_params, v1.host_rule), ("https://x.com/u/status/1?s=20", 1, ["utm_source"], None))
        v2 = R.canonicalize("https://x.com/u/status/1?s=20&utm_source=m", version=2)
        self.assertEqual((v2.url, v2.version, v2.dropped_params, v2.host_rule), ("https://x.com/u/status/1", 2, ["utm_source", "s"], "x"))
        self.assertEqual(R.canonicalize("https://x.com/u/status/1?s=20").url, v2.url)
        self.assertEqual(R.canonical_object("https://pub.substack.com/p/a?r=x", 1)["canonical_url"], "https://pub.substack.com/p/a?r=x")
        self.assertEqual(R.canonical_object("https://pub.substack.com/p/a?r=x", 1)["canonical_version"], 1)
        self.assertEqual(R.canonicalize("https://arxiv.org/abs/2401.12345v1", version=1).version, 1)
        self.assertEqual(R.canonicalize("https://youtu.be/abc", version=1).version, 1)

    def test_version_3_drops_the_ad_click_and_analytics_keys(self):
        """A24: v3 = v2 + TRACKING_KEYS_V3, on every host. v1 and v2 keep those keys: a replay of a receipt
        recorded under them binds the key it always had."""
        url = "https://ads.example.com/soshie?gad_source=1&gad_campaignid=23288585195&x=1"
        v3 = R.canonicalize(url)
        self.assertEqual((v3.url, v3.version, v3.dropped_params, v3.host_rule),
                         ("https://ads.example.com/soshie?x=1", 3, ["gad_source", "gad_campaignid"], None))
        self.assertEqual(R.canonicalize(url, version=3).url, v3.url)
        for frozen in (1, 2):
            self.assertEqual(R.canonicalize(url, version=frozen).url, url, "v%d keeps the click parameters" % frozen)
        self.assertEqual(R.canonicalize("https://ads.example.com/soshie?gad_source=5&gclsrc=aw.ds&x=1").url, v3.url,
                         "two clicks on one ad are one resource")
        for key in ("gad_source", "gad_campaignid", "gclsrc", "li_fat_id", "ajs_aid", "ajs_uid", "ajs_event",
                    "ajs_prop_campaign", "ajs_trait_plan", "AJS_PROP_X", "__hstc", "__hssc", "__hsfp"):
            self.assertTrue(R.is_tracking_key(key), key)
            self.assertTrue(R.is_tracking_key(key, 3), key)
            self.assertFalse(R.is_tracking_key(key, 2), key)
            self.assertFalse(R.is_tracking_key(key, 1), key)
        for key in ("gad", "gadget_source", "ajs", "ajs_propx", "ajs_event_x", "li_fat", "hstc", "__hs", "GAD_SOURCE"):
            self.assertFalse(R.is_tracking_key(key), "%s only resembles a listed key" % key)
        for key in ("utm_source", "fbclid", "gclid"):
            for version in R.VERSIONS:
                self.assertTrue(R.is_tracking_key(key, version), "the v1 list holds under v%d" % version)
        # the host rules of v2 still apply, after the global keys
        x = R.canonicalize("https://x.com/u/status/1?s=20&gad_source=1")
        self.assertEqual((x.url, x.dropped_params, x.host_rule), ("https://x.com/u/status/1", ["gad_source", "s"], "x"))
        self.assertEqual(R.canonicalize("https://x.com/u/status/1?s=20&gad_source=1", version=2).url, "https://x.com/u/status/1?gad_source=1")
        # idempotent, and a percent-encoded key is the same key
        self.assertEqual(R.canonicalize(v3.url).url, v3.url)
        self.assertEqual(R.canonicalize("https://example.com/p?gad%5Fsource=1&a=b").url, "https://example.com/p?a=b")

    def test_tracking_keys_constant(self):
        for key in ("utm_source", "utm_x", "fbclid", "hsCtaTracking", "hide_intro_popup", "_ga"):
            self.assertTrue(R.is_tracking_key(key), key)
        for key in ("s", "ref", "q", "page", "id", "utm"):
            self.assertFalse(R.is_tracking_key(key), key)

    def test_dropped_params_and_fragment_recorded(self):
        c = R.canonicalize("https://example.com/p?utm_source=a&s=1&fbclid=2#intro")
        self.assertEqual(c.dropped_params, ["utm_source", "fbclid"])
        self.assertEqual(c.dropped_fragment, "intro")
        self.assertIsNone(c.host_rule)
        self.assertEqual(R.canonicalize("https://arxiv.org/abs/2401.12345v1").host_rule, "arxiv")
        self.assertEqual(R.canonicalize("https://youtu.be/abc").host_rule, "youtube")

    def test_youtube_keeps_v_alone(self):
        """The video is the resource: the navigation context (list, index, t, si, feature, pp) and every other
        parameter are dropped — there is no separate list of navigation keys to keep in step."""
        c = R.canonicalize("https://www.youtube.com/watch?v=abc123&list=PLx&index=3&t=10s&si=zzz&feature=share&pp=ygU&foo=bar")
        self.assertEqual(c.url, "https://www.youtube.com/watch?v=abc123")
        self.assertEqual(c.dropped_params, ["list", "index", "t", "si", "feature", "pp", "foo"])
        self.assertFalse(hasattr(R, "YOUTUBE_NAV_KEYS"))

    def test_host_share_keys(self):
        """GH #12: `s`/`t` on X and `r` on *.substack.com are share tags, dropped on those hosts only; the
        rule names itself in host_rule and records the dropped keys; elsewhere the same keys are page keys."""
        c = R.canonicalize("https://x.com/a/status/1?s=20&t=zz&lang=en")
        self.assertEqual(c.url, "https://x.com/a/status/1?lang=en")
        self.assertEqual(c.dropped_params, ["s", "t"])
        self.assertEqual(c.host_rule, "x")
        c = R.canonicalize("https://www.twitter.com/a/status/1?utm_source=m&s=20")
        self.assertEqual((c.url, c.dropped_params), ("https://www.twitter.com/a/status/1", ["utm_source", "s"]))
        c = R.canonicalize("https://pub.substack.com/p/post?r=abc&utm_medium=ios")
        self.assertEqual((c.url, c.dropped_params, c.host_rule), ("https://pub.substack.com/p/post", ["utm_medium", "r"], "substack"))
        c = R.canonicalize("https://x.com/a/status/1")
        self.assertIsNone(c.host_rule)
        self.assertEqual(c.dropped_params, [])
        for url in ("https://example.com/p?s=20&t=zz", "https://example.com/p?r=abc", "https://substack.com/home?r=abc"):
            c = R.canonicalize(url)
            self.assertEqual(c.url, url, url)
            self.assertIsNone(c.host_rule)
        self.assertEqual(R.HOST_SHARE_KEYS, {"x": ("s", "t"), "substack": ("r", "showWelcomeOnShare")})
        # the apex reader app: post paths only
        c = R.canonicalize("https://substack.com/@pub/p-1?r=a&showWelcomeOnShare=true")
        self.assertEqual((c.url, c.host_rule, c.dropped_params), ("https://substack.com/@pub/p-1", "substack", ["r", "showWelcomeOnShare"]))
        self.assertEqual(R.canonicalize("https://substack.com/inbox/post/1?r=a").url, "https://substack.com/inbox/post/1")
        for url in ("https://substack.com/home?r=a", "https://www.substack.com/@pub?r=a", "https://substack.com/@pub/notes?r=a"):
            self.assertEqual(R.canonicalize(url).url, url, url)
        self.assertEqual(R.canonicalize("https://substack.com/@pub/p-1?r=a", version=1).url, "https://substack.com/@pub/p-1?r=a")
        self.assertEqual(R.resolve("https://x.com/a/status/1?s=20").kind, "page")

    def test_arxiv_resolution(self):
        res = R.resolve("https://arxiv.org/pdf/2401.12345v2")
        self.assertEqual(res.kind, "arxiv")
        self.assertEqual(res.canonical.url, "https://arxiv.org/abs/2401.12345")
        self.assertEqual(res.metadata_url, "https://arxiv.org/abs/2401.12345v2")
        self.assertEqual(res.fetch_url, "https://arxiv.org/html/2401.12345v2")
        self.assertEqual(res.requested_version, 2)
        res = R.resolve("https://arxiv.org/abs/2401.12345")
        self.assertEqual(res.metadata_url, "https://arxiv.org/abs/2401.12345")
        self.assertIsNone(res.requested_version)
        self.assertEqual(R.arxiv_parts("https://arxiv.org/abs/2401.12345v7"), ("2401.12345", 7))
        self.assertIsNone(R.arxiv_parts("https://example.com/abs/2401.12345"))

    def test_invalid_url_is_typed(self):
        try:
            R.canonicalize("ftp://x/")
        except R.InvalidURL as exc:
            self.assertEqual(exc.error_class, "invalid-url")
            self.assertIsInstance(exc, ValueError)
        else:
            self.fail("ftp accepted")


class CanonicalOnlyCLI(unittest.TestCase):
    def test_object_matches_the_fixture_schema(self):
        rc, out, err = run_cli([os.path.join(BIN, "capture-fetch.py"), "--canonical-only",
                                "https://Example.com/post?utm_source=x&s=alpha#intro"])
        self.assertEqual(rc, 0, err)
        obj = json.loads(out)
        fixture = expected_shapes("canonical.json")
        assert_same_keys(self, obj, fixture, "mnemon-canonical/1")
        self.assertEqual(obj["schema"], "mnemon-canonical/1")
        self.assertEqual(obj["canonical_url"], "https://example.com/post?s=alpha")
        self.assertEqual(obj["canonical_version"], 3)
        rc, out, err = run_cli([os.path.join(BIN, "capture-fetch.py"), "--canonical-only", "--canonical-version", "1",
                                "https://x.com/u/status/1?s=20"])
        self.assertEqual(rc, 0, err)
        self.assertEqual((json.loads(out)["canonical_url"], json.loads(out)["canonical_version"]), ("https://x.com/u/status/1?s=20", 1))
        rc, out, err = run_cli([os.path.join(BIN, "capture-fetch.py"), "--canonical-only", "https://x.com/u/status/1?s=20"])
        self.assertEqual((json.loads(out)["canonical_url"], json.loads(out)["canonical_version"]), ("https://x.com/u/status/1", 3))
        rc, out, err = run_cli([os.path.join(BIN, "capture-fetch.py"), "--canonical-only", "--canonical-version", "2",
                                "https://ads.example.com/l?gad_source=1"])
        self.assertEqual((json.loads(out)["canonical_url"], json.loads(out)["canonical_version"]), ("https://ads.example.com/l?gad_source=1", 2),
                         "v2 stays callable and keeps the click parameter (the replay of a v2 receipt)")
        rc, out, err = run_cli([os.path.join(BIN, "capture-fetch.py"), "--canonical-only", "https://ads.example.com/l?gad_source=1"])
        self.assertEqual((json.loads(out)["canonical_url"], json.loads(out)["canonical_version"]), ("https://ads.example.com/l", 3))
        rc, out, err = run_cli([os.path.join(BIN, "capture-fetch.py"), "--canonical-only", "--canonical-version", "4", "https://x.com/"])
        self.assertEqual(rc, 2)
        self.assertEqual(obj["kind"], "page")
        self.assertEqual(obj["fetch_url"], "https://example.com/post?s=alpha")
        self.assertIsNone(obj["requested_version"])
        self.assertEqual(obj["url"], "https://Example.com/post?utm_source=x&s=alpha#intro")

    def test_trimmed_url_and_arxiv(self):
        rc, out, _ = run_cli([os.path.join(BIN, "capture-fetch.py"), "--canonical-only", "  https://arxiv.org/abs/2401.12345v3 "])
        obj = json.loads(out)
        self.assertEqual(rc, 0)
        self.assertEqual(obj["url"], "https://arxiv.org/abs/2401.12345v3")
        self.assertEqual(obj["kind"], "arxiv")
        self.assertEqual(obj["requested_version"], 3)

    def test_invalid_exits_2(self):
        rc, out, err = run_cli([os.path.join(BIN, "capture-fetch.py"), "--canonical-only", "ftp://example.com/x"])
        self.assertEqual(rc, 2)
        self.assertEqual(out, "")
        obj = json.loads(err.strip().splitlines()[-1])
        self.assertEqual(obj["error_class"], "invalid-url")

    def test_stdin_batch(self):
        rc, out, err = run_cli([os.path.join(BIN, "capture-fetch.py"), "--canonical-only", "--stdin"],
                               stdin=b"https://example.com/a?utm_source=1\nftp://bad/\n\nhttps://youtu.be/abc\n")
        self.assertEqual(rc, 0, err)
        lines = [json.loads(l) for l in out.splitlines() if l.strip()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["canonical_url"], "https://example.com/a")
        self.assertEqual(lines[1]["error_class"], "invalid-url")
        self.assertEqual(lines[1]["url"], "ftp://bad/")
        self.assertEqual(lines[2]["kind"], "youtube")


if __name__ == "__main__":
    unittest.main()
