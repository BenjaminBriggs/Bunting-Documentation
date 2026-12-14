"""Tests for the documentation scripts. Run: python3 -m unittest discover scripts"""

import sys
import tempfile
import unittest
import urllib.error
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_facts  # noqa: E402
import check_release  # noqa: E402
import docs_gate  # noqa: E402
import lint_docs  # noqa: E402
import pending_docs  # noqa: E402


def write(root, rel, text):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class GateTests(unittest.TestCase):
    watched = docs_gate.patterns("src/**\nPackage.swift\n")
    ignored = docs_gate.patterns("**/*.test.ts\n")
    pr_url = "https://github.com/BenjaminBriggs/Bunting-Admin/pull/7"
    docs_link = "Docs: https://github.com/BenjaminBriggs/Bunting-Documentation/pull/12"

    def decide(self, files, body="", labels=(), author="someone", docs_prs=None):
        prs = docs_prs if docs_prs is not None else {}

        def fetch(number):
            if docs_prs is None:
                raise AssertionError("the gate fetched a docs pull request it shouldn't have")
            return prs.get(number)

        return docs_gate.decide(body, list(labels), author, files, self.watched, self.ignored, self.pr_url, fetch)

    def test_globs(self):
        rx = docs_gate.glob_to_regex
        self.assertTrue(rx("src/**").match("src/a/b.ts"))
        self.assertTrue(rx("**/*.test.ts").match("x.test.ts"))
        self.assertTrue(rx("**/*.test.ts").match("a/b/x.test.ts"))
        self.assertFalse(rx("src/*").match("src/a/b.ts"))
        self.assertTrue(rx("bunting*/src/main/**").match("bunting-android/src/main/A.kt"))

    def test_non_user_facing_change_passes(self):
        self.assertTrue(self.decide(["README.md", "src/lib/a.test.ts"])[0])

    def test_user_facing_change_needs_docs(self):
        self.assertFalse(self.decide(["src/lib/a.ts"])[0])

    def test_linked_docs_pr_must_exist_be_live_and_link_back(self):
        files = ["src/lib/a.ts"]
        back = {"state": "open", "merged_at": None, "body": f"Code: {self.pr_url}"}
        self.assertTrue(self.decide(files, body=self.docs_link, docs_prs={"12": back})[0])
        merged = dict(back, state="closed", merged_at="2026-12-01T00:00:00Z")
        self.assertTrue(self.decide(files, body=self.docs_link, docs_prs={"12": merged})[0])

        passed, message = self.decide(files, body=self.docs_link, docs_prs={})
        self.assertFalse(passed)
        self.assertIn("doesn't exist", message)
        passed, message = self.decide(files, body=self.docs_link, docs_prs={"12": dict(back, state="closed")})
        self.assertFalse(passed)
        self.assertIn("closed without merging", message)
        # Docs CI only reads full URLs, so shorthand doesn't count as a link back.
        for body in ("Bunting-Admin#70", "https://github.com/BenjaminBriggs/Bunting-Admin/pull/70", "BenjaminBriggs/Bunting-Admin#70",
                     "BenjaminBriggs/Bunting-Admin#7"):
            passed, message = self.decide(files, body=self.docs_link, docs_prs={"12": dict(back, body=body)})
            self.assertFalse(passed, body)
            self.assertIn("doesn't link back", message)

    def test_label_beats_a_stale_link_and_any_live_link_passes(self):
        files = ["src/lib/a.ts"]
        back = {"state": "open", "merged_at": None, "body": f"Code: {self.pr_url}"}
        closed = dict(back, state="closed")
        self.assertTrue(self.decide(files, body=self.docs_link, labels=["no-docs-needed"], docs_prs={"12": closed})[0])
        self.assertTrue(self.decide(files, body=self.docs_link + "\n- [x] No docs needed: comment typo only", docs_prs={"12": closed})[0])
        two = "Follow-up to https://github.com/BenjaminBriggs/Bunting-Documentation/pull/30\n" + self.docs_link
        docs = {"30": dict(back, body="unrelated"), "12": back}
        self.assertTrue(self.decide(files, body=two, docs_prs=docs)[0])
        self.assertEqual(docs_gate.companion_ref(two, self.pr_url, docs.get), "refs/pull/12/head")
        # A merged docs pull request is read from main, which has it.
        merged = dict(back, state="closed", merged_at="2026-12-01T00:00:00Z")
        self.assertEqual(docs_gate.companion_ref(self.docs_link, self.pr_url, {"12": merged}.get), "main")
        self.assertIn("(merged)", self.decide(files, body=self.docs_link, docs_prs={"12": merged})[1])

    def test_an_unreadable_link_only_fails_that_link(self):
        import urllib.error
        files = ["src/lib/a.ts"]
        back = {"state": "open", "merged_at": None, "body": f"Code: {self.pr_url}"}

        def fetch(number):
            if number == "99":
                raise urllib.error.HTTPError("u", 403, "rate limited", {}, None)
            return back
        body = "https://github.com/BenjaminBriggs/Bunting-Documentation/pull/12\nhttps://github.com/BenjaminBriggs/Bunting-Documentation/pull/99"
        self.assertTrue(docs_gate.decide(body, [], "x", files, self.watched, self.ignored, self.pr_url, fetch)[0])
        only_bad = "https://github.com/BenjaminBriggs/Bunting-Documentation/pull/99"
        passed, message = docs_gate.decide(only_bad, [], "x", files, self.watched, self.ignored, self.pr_url, fetch)
        self.assertFalse(passed)
        self.assertIn("Couldn't read", message)
        # A labeled or non-user-facing pull request never asks GitHub.
        self.assertTrue(docs_gate.decide(only_bad, ["no-docs-needed"], "x", files, self.watched, self.ignored, self.pr_url, fetch)[0])
        self.assertTrue(docs_gate.decide(only_bad, [], "x", ["README.md"], self.watched, self.ignored, self.pr_url, fetch)[0])
        self.assertEqual(docs_gate.companion_ref(only_bad, self.pr_url, fetch), "main")

    def test_link_in_an_html_comment_does_not_count(self):
        self.assertFalse(self.decide(["src/lib/a.ts"], body=f"<!-- {self.docs_link} -->")[0])

    def test_label_or_reasoned_tick_passes(self):
        files = ["src/lib/a.ts"]
        self.assertTrue(self.decide(files, labels=["no-docs-needed"])[0])
        self.assertTrue(self.decide(files, body="- [x] No docs needed: internal refactor")[0])
        self.assertFalse(self.decide(files, body="- [ ] No docs needed: internal refactor")[0])
        passed, message = self.decide(files, body="- [x] No docs needed")
        self.assertFalse(passed)
        self.assertIn("gives no reason", message)
        self.assertFalse(self.decide(files, body="- [x] No docs needed: n/a")[0])
        self.assertTrue(self.decide(files, body="- [x] No docs needed: refactor")[0])
        self.assertFalse(self.decide(files, body="- [x] No docs needed: <!-- replace this comment with why -->")[0])

    def test_bots_are_exempt(self):
        self.assertTrue(self.decide(["src/lib/a.ts"], author="dependabot[bot]")[0])


class CompanionTests(unittest.TestCase):
    def test_companion_ref_ignores_comments(self):
        exists = lambda number: {"number": number} if number != "404" else None  # noqa: E731
        ref = lambda body: docs_gate.companion_ref(body, "", exists)  # noqa: E731
        self.assertEqual(ref("Docs pull request: https://github.com/BenjaminBriggs/Bunting-Documentation/pull/<!-- add -->"), "main")
        self.assertEqual(ref("<!-- https://github.com/BenjaminBriggs/Bunting-Documentation/pull/7 -->"), "main")
        self.assertEqual(ref("Docs: https://github.com/BenjaminBriggs/Bunting-Documentation/pull/12<!-- x -->"), "refs/pull/12/head")
        self.assertEqual(ref("Docs: https://github.com/BenjaminBriggs/Bunting-Documentation/pull/404"), "main")

    def test_link_back_inside_a_comment_does_not_count(self):
        url = "https://github.com/BenjaminBriggs/Bunting-Admin/pull/5"
        self.assertFalse(docs_gate.links_back("<!-- github.com/BenjaminBriggs/Bunting-Admin/pull/5 -->", url))
        self.assertTrue(docs_gate.links_back("github.com/BenjaminBriggs/Bunting-Admin/pull/5", url))


class PendingDocsTests(unittest.TestCase):
    def test_open_docs_pr_after_merged_code_pr(self):
        from datetime import datetime, timezone
        link = "Docs pull request: https://github.com/BenjaminBriggs/Bunting-Documentation/pull/{}"
        pulls = {
            "BenjaminBriggs/Bunting-Admin": [
                {"number": 1, "merged_at": "2026-12-01T10:00:00Z", "body": link.format(7)},   # docs open: reported
                {"number": 2, "merged_at": "2026-12-01T10:00:00Z", "body": link.format(8)},   # docs merged
                {"number": 3, "merged_at": "2026-12-09T10:00:00Z", "body": link.format(7)},   # within the grace period
                {"number": 4, "merged_at": None, "body": link.format(7)},                     # closed unmerged
                {"number": 5, "merged_at": "2026-12-01T10:00:00Z", "body": "<!-- " + link.format(7) + " -->"},
            ],
        }
        pulls["BenjaminBriggs/Bunting-Swift"] = [
            {"number": 6, "merged_at": "2026-12-01T10:00:00Z", "body": link.format(9)},  # docs closed unmerged: reported
            {"number": 7, "merged_at": "2026-12-01T10:00:00Z", "body": link.format(9) + "\n" + link.format(8)},  # replaced by a merged one
            {"number": 8, "merged_at": "2026-12-01T10:00:00Z", "body": link.format(404)},  # no such docs pull request
            {"number": 9, "merged_at": "2026-12-01T10:00:00Z", "body": link.format(9) + "\n" + link.format(7)},  # the open one is reported
            {"number": 10, "merged_at": "2026-12-01T10:00:00Z", "body": link.format(9) + "\n- [x] No docs needed: reverted the user-facing part"},
            {"number": 11, "merged_at": "2026-12-01T10:00:00Z", "body": link.format(9), "labels": [{"name": "no-docs-needed"}]},
        ]
        docs = {"7": {"state": "open"}, "8": {"state": "closed", "merged_at": "2026-12-01T11:00:00Z"},
                "9": {"state": "closed", "merged_at": None}}

        def fetch(path):
            if "/pulls?" in path:
                return pulls.get(path.split("/pulls?")[0][len("repos/"):], [])
            number = path.rsplit("/", 1)[1]
            if number not in docs:
                raise urllib.error.HTTPError(path, 404, "Not Found", {}, None)
            return docs[number]

        found = pending_docs.pending(fetch, now=datetime(2026, 12, 10, tzinfo=timezone.utc))
        self.assertEqual(found, [("BenjaminBriggs/Bunting-Admin", 1, "2026-12-01", "7", "open"),
                                 ("BenjaminBriggs/Bunting-Swift", 6, "2026-12-01", "9", "closed"),
                                 ("BenjaminBriggs/Bunting-Swift", 8, "2026-12-01", "404", "missing"),
                                 ("BenjaminBriggs/Bunting-Swift", 9, "2026-12-01", "7", "open")])
        text = pending_docs.report(found)
        self.assertIn("Bunting-Admin#1 (merged 2026-12-01)", text)
        self.assertIn("Bunting-Documentation#9, which was closed without merging", text)


class FactHelperTests(unittest.TestCase):
    def test_route_path(self):
        rp = check_facts.route_path
        self.assertEqual(rp("src/app/api/apps/[id]/route.ts"), "/api/apps/{id}")
        self.assertEqual(rp("src/app/api/auth/[...nextauth]/route.ts"), "/api/auth/{...nextauth}")
        self.assertEqual(rp("src/app/api/(internal)/health/route.ts"), "/api/health")

    def test_slugify_matches_mkdocs(self):
        self.assertEqual(check_facts.slugify("Decoding rules (v1 contract)"), "decoding-rules-v1-contract")
        self.assertEqual(check_facts.slugify("`fetch-config` reports a signature failure"), "fetch-config-reports-a-signature-failure")
        self.assertEqual(check_facts.slugify("Events, Identity & Advanced"), "events-identity-advanced")

    def test_duplicate_headings_get_suffixes(self):
        anchors = check_facts.markdown_anchors("# A\n## Setup\n## Setup\n```\n# not a heading\n```\n")
        self.assertEqual(anchors, {"a", "setup", "setup_1"})


class FactCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.docs = root / "docs-repo" / "docs"
        write(self.docs, "index.md", "# Home\n")
        write(self.docs, "reference/config-artifact.md", "# Spec\n\n## Bucketing\n")
        write(self.docs, "developers/admin/configuration.md", "# Config\n\n| Variable | Use |\n|---|---|\n| `S3_BUCKET` | bucket |\n| `GONE_VAR` | removed |\n")
        self.admin = root / "admin"
        write(self.admin, "src/lib/storage.ts", "const b = process.env.S3_BUCKET;\nconst r = env.S3_REGION;\n")
        self.report = check_facts.Report()

    def tearDown(self):
        self.tmp.cleanup()

    def messages(self):
        return "\n".join(m for _, m in self.report.problems)

    def test_env_vars_checked_both_ways(self):
        check_facts.check_admin_env(self.admin, self.docs, self.report)
        self.assertIn("S3_REGION is read in src/lib/storage.ts", self.messages())
        self.assertIn("GONE_VAR is in the configuration table", self.messages())
        self.assertNotIn("S3_BUCKET", self.messages())

    def test_prose_and_tests_do_not_keep_a_variable_alive(self):
        write(self.admin, "CHANGELOG.md", "- Removed GONE_VAR.\n")
        write(self.admin, "tests/unit/env.test.ts", "process.env.GONE_VAR = 'x';\n")
        check_facts.check_admin_env(self.admin, self.docs, self.report)
        self.assertIn("GONE_VAR is in the configuration table", self.messages())

    def test_default_is_compared_exactly(self):
        write(self.docs, "developers/admin/configuration.md",
              "# Config\n\n| Variable | Required | Default | Use |\n|---|---|---|---|\n| `S3_BUCKET` | No | `60` | x |\n")
        write(self.admin, "src/lib/storage.ts", "const b = process.env.S3_BUCKET ?? 6;\n")
        check_facts.check_admin_env_defaults(self.admin, self.docs, self.report)
        self.assertIn("S3_BUCKET defaults to '6'", self.messages())

    def test_env_vars_read_by_destructuring_or_lookup(self):
        write(self.admin, "src/lib/auth.ts", "const { AUTH_SECRET, AUTH_URL: url = '' } = process.env;\n")
        write(self.admin, "src/lib/kms.ts", "for (const k of ['KMS_KEY_ID', 'KMS_REGION']) use(process.env[k]);\n")
        found = check_facts.admin_env_vars(self.admin)
        for name in ("AUTH_SECRET", "AUTH_URL", "KMS_KEY_ID", "KMS_REGION", "S3_BUCKET", "S3_REGION"):
            self.assertIn(name, found)

    def test_defaults_must_match_code(self):
        write(self.admin, "src/app/setup/app/page.tsx", "{ minIntervalHours: 6, hardTtlDays: 7 }\n")
        write(self.admin, "src/lib/bootstrap.ts", "min_interval_seconds ?? 21600\nhard_ttl_days ?? 7\n")
        write(self.admin, "src/app/api/bootstrap/plist/route.ts", "min_interval_seconds ?? 21600\nhard_ttl_days ?? 7\n")
        write(self.admin, "src/middleware.ts", "{ limit: 10, windowMs: 60_000 }\n")
        write(self.docs, "reference/bootstrap.md", "\n".join([
            "# Bootstrap",
            "The default `min_interval_seconds` is 3600.",
            "The SDK has no built-in default for `min_interval_seconds`.",
            "Apps check for updates at most every 6 hours, and the hard TTL is 30 days.",
            "<key>min_interval_seconds</key>",
            "<integer>21600</integer>",
            "If missing, `hard_ttl_days` defaults to 7.",
            "Publishing is limited to 10 requests per minute.",
        ]))
        check_facts.check_defaults({"admin": self.admin}, self.docs, self.report)
        text = self.messages()
        self.assertIn("bootstrap.md:2: states the default minimum fetch interval as 3600", text)
        self.assertIn("bootstrap.md:4: states the default hard TTL as 30", text)
        self.assertEqual(len(self.report.problems), 2, text)

    def test_defaults_must_agree_across_code(self):
        write(self.admin, "src/app/setup/app/page.tsx", "{ minIntervalHours: 1, hardTtlDays: 7 }\n")
        write(self.admin, "src/lib/bootstrap.ts", "min_interval_seconds ?? 21600\nhard_ttl_days ?? 7\n")
        write(self.admin, "src/app/api/bootstrap/plist/route.ts", "min_interval_seconds ?? 21600\nhard_ttl_days ?? 7\n")
        write(self.admin, "src/middleware.ts", "{ limit: 10, windowMs: 60_000 }\n")
        check_facts.check_defaults({"admin": self.admin}, self.docs, self.report)
        self.assertIn("the code disagrees with itself ([3600, 21600])", self.messages())

    def swift_repo(self):
        swift = Path(self.tmp.name) / "swift"
        write(swift, "Sources/Bunting/Bunting.swift", "\n".join([
            "public final class Bunting {",
            "    public static func configure(environment: Environment = .production) throws {}",
            "    public func bool(_ key: String, default defaultValue: Bool) -> Bool {",
            "        let local = 1",
            "        return defaultValue",
            "    }",
            "    func refresh() async {}  // internal: not part of the API",
            "    public var store: StoreNamespace { StoreNamespace() }",
            "}",
            "enum WireValue { case bool(Bool) }",
        ]))
        write(swift, "Sources/Bunting/BuntingEventsDelegate.swift",
              "public protocol BuntingEventsDelegate: AnyObject {\n    func didCompleteFetch(success: Bool, error: Error?)\n}\n")
        write(swift, "Sources/Bunting/Storage/BootstrapConfig.swift",
              'enum CodingKeys: String, CodingKey {\n case endpointURL = "endpoint_url"\n case fetchPolicy = "fetch_policy"\n}\n')
        return swift

    def test_swift_snippets_must_match_the_public_api(self):
        swift = self.swift_repo()
        write(self.docs, "developers/swift/page.md", "\n".join([
            "# Page", "", "```swift",
            "try Bunting.configure()",
            "Bunting.shared.bool(\"a/b\", default: false)",
            "Bunting.shared.bool(\"a/b\", fallback: false)",
            "Bunting.shared.setUp()",
            "await Bunting.shared.refresh()",
            "Bunting.shared.store.useNewPaywall",
            "final class Observer: BuntingEventsDelegate {",
            "    func didCompleteFetch(succeeded: Bool, error: Error?) {}",
            "}",
            "```",
        ]))
        check_facts.check_symbols({"swift": swift}, self.docs, self.report)
        text = self.messages()
        self.assertIn("Bunting.bool(fallback:), which matches no declaration's argument labels", text)
        self.assertIn("calls Bunting.setUp(...)", text)
        self.assertIn("calls Bunting.refresh(...)", text)
        self.assertIn("didCompleteFetch(succeeded, error) doesn't match", text)
        self.assertEqual(len(self.report.problems), 4, text)

    def test_kotlin_snippets_must_match_the_public_api(self):
        android = Path(self.tmp.name) / "android"
        write(android, "bunting/src/main/kotlin/Bunting.kt", "\n".join([
            "object Bunting {",
            "    val instance: BuntingClient get() = TODO()",
            "    fun bool(key: String, default: Boolean): Boolean = default",
            "    private fun secret() {}",
            "}",
            "class BuntingClient {",
            "    fun refresh() {}",
            "}",
            "interface BuntingEventsListener {",
            "    fun didCompleteFetch(success: Boolean, error: Throwable?) {}",
            "}",
        ]))
        write(android, "bunting-codegen-gradle/src/main/kotlin/WireContract.kt", "object WireContract { fun string() {} }\n")
        write(android, "bunting-android/src/main/kotlin/BuntingAndroid.kt", "fun Bunting.configure(context: Context, environment: Environment) {}\n")
        write(self.docs, "developers/android/page.md", "\n".join([
            "# Page", "", "```kotlin",
            "Bunting.configure(context, environment = Environment.PRODUCTION)",
            "Bunting.bool(\"a/b\", default = false)",
            "Bunting.bool(\"a/b\", fallback = false)",
            "Bunting.string(\"a/b\", default = \"\")",
            "Bunting.secret()",
            "Bunting.instance.refresh()",
            "object : BuntingEventsListener {",
            "    override fun didCompleteFetching(success: Boolean, error: Throwable?) {}",
            "}",
            "```",
        ]))
        check_facts.check_symbols({"android": android}, self.docs, self.report)
        text = self.messages()
        self.assertIn("passes fallback to Bunting.bool", text)
        self.assertIn("calls Bunting.string(...)", text)
        self.assertIn("calls Bunting.secret(...)", text)
        self.assertIn("didCompleteFetching is not a BuntingEventsListener method", text)
        self.assertEqual(len(self.report.problems), 4, text)

    def test_swift_types_need_a_public_initializer_with_those_labels(self):
        swift = self.swift_repo()
        write(swift, "Sources/Bunting/Types.swift", "\n".join([
            "public struct DebugView: View {",
            "    public init() {}",
            "    public var body: some View { Text(\"x\") }",
            "}",
            "public struct Context {",
            "    public init(platform: String, region: String? = nil) {}",
            "}",
            "public struct Internal { let a: Int }",
            "public enum Mode { case a }",
        ]))
        write(self.docs, "developers/swift/page.md", "\n".join([
            "# Page", "", "```swift",
            "DebugView()",
            "DebugView(title: \"x\")",
            "Context(platform: \"ios\")",
            "Context(platform: \"ios\", locale: \"en\")",
            "Internal(a: 1)",
            "BuntingMissingView()",
            "struct BuntingMine { }",
            "BuntingMine()",
            "Text(\"not ours\")",
            "```",
        ]))
        check_facts.check_symbols({"swift": swift}, self.docs, self.report)
        text = self.messages()
        self.assertIn("creates DebugView(title:), which matches no public initializer", text)
        self.assertIn("creates Context(platform:, locale:)", text)
        self.assertIn("creates Internal(...), which has no public initializer", text)
        self.assertIn("uses BuntingMissingView(...), which the Swift SDK doesn't declare", text)
        self.assertEqual(len(self.report.problems), 4, text)

    def test_trailing_closure_only_when_passed(self):
        fit = check_facts.swift_labels_fit
        params = [("key", False), ("onChange", False)]
        self.assertTrue(fit(params, ["key"], trailing_closure=True))
        self.assertFalse(fit(params, ["key"], trailing_closure=False))
        self.assertTrue(fit([("key", False), ("mode", True)], ["key"]))
        code = 'Watch(key: "a") { _ in }\nWatch(key: "b")\n'
        self.assertEqual(check_facts.call_arguments(code, code.index("(")), ('key: "a"', True))
        second = code.index("(", code.index("\n"))
        self.assertEqual(check_facts.call_arguments(code, second), ('key: "b"', False))

    def test_property_reads_and_prose_api(self):
        swift = self.swift_repo()
        android = Path(self.tmp.name) / "android"
        write(android, "bunting/src/main/kotlin/Bunting.kt", "\n".join([
            "object Bunting { val state: Int = 0\n val instance: BuntingClient get() = TODO() }",
            "class BuntingClient { val localId: String = \"\" }",
            "interface BuntingEventsListener {}",
        ]))
        write(android, "bunting/src/main/kotlin/BuntingState.kt", "data class BuntingState(\n    val etag: String?,\n    val localId: String?,\n)\n")
        write(self.docs, "developers/swift/advanced.md", "\n".join([
            "# Advanced", "", "```swift",
            "let s = Bunting.shared.store",
            "let f = Bunting.shared.fingerprint",
            "let m = Bunting.shared.maxRetries  // max_retries",
            "```", "",
            "| Property | Type | Meaning |", "|---|---|---|", "| `store` | `X` | ok |", "| `configVersion` | `String?` | gone |", "",
            "Read `Bunting.shared.lastFetch` or `Bunting.shared.store.useNew`.",
        ]))
        write(self.docs, "developers/android/advanced.md", "\n".join([
            "# Advanced", "", "```kotlin",
            "val id = Bunting.instance.localID",
            "val ok = Bunting.instance.localId",
            "```", "",
            "`BuntingState` carries `etag` and `configSource`. It is empty until `configure` runs.",
        ]))
        check_facts.check_symbols({"swift": swift, "android": android}, self.docs, self.report)
        text = self.messages()
        self.assertIn("Swift snippet reads Bunting.fingerprint", text)
        self.assertIn("status properties table lists configVersion", text)
        self.assertIn("names Bunting.shared.lastFetch", text)
        self.assertIn("Kotlin snippet reads Bunting.instance.localID", text)
        self.assertIn("BuntingState fields leaves out localId; lists configSource", text)
        self.assertEqual(len(self.report.problems), 5, text)

    def test_kotlin_types_and_gradle_extension(self):
        android = Path(self.tmp.name) / "android"
        write(android, "bunting/src/main/kotlin/Bunting.kt", "object Bunting {}\nclass BuntingClient {}\ninterface BuntingEventsListener {}\n")
        write(android, "bunting/src/main/kotlin/Options.kt", "\n".join([
            "class BuntingOptions(",
            "    val dataDir: File,",
            "    @Suppress(\"x\") val scope: Scope = Scope(),",
            ")",
            "@Composable",
            "fun BuntingDebugScreen(client: BuntingClient = Bunting.instance, modifier: Modifier = Modifier) {}",
            "internal class BuntingSecret()",
        ]))
        write(android, "bunting-codegen-gradle/src/main/kotlin/Plugin.kt", "\n".join([
            "abstract class BuntingCodegenExtension {",
            "    abstract val packageName: Property<String>",
            "    abstract val seedConfig: RegularFileProperty",
            "}",
            "class P { fun apply() { project.extensions.create(\"buntingCodegen\", BuntingCodegenExtension::class.java) } }",
        ]))
        write(self.docs, "developers/android/page.md", "\n".join([
            "# Page", "", "```kotlin",
            "BuntingOptions(dataDir = dir, scope = scope)",
            "BuntingOptions(dataDir = dir, context = ctx)",
            "BuntingDebugScreen(modifier = Modifier)",
            "BuntingDebugScreen(showReset = true)",
            "BuntingSecret()",
            "```", "", "```kotlin",
            "buntingCodegen {",
            "    packageName = \"com.example\"",
            "    packageNam.set(\"x\")",
            "}",
            "```", "",
            "| Property | Default |", "|---|---|", "| `packageName` | x |", "| `seedDir` | y |", "",
        ]))
        check_facts.check_symbols({"android": android}, self.docs, self.report)
        text = self.messages()
        self.assertIn("passes context to BuntingOptions(...)", text)
        self.assertIn("passes showReset to BuntingDebugScreen(...)", text)
        self.assertIn("uses BuntingSecret(...), which the Android SDK doesn't declare publicly", text)
        self.assertIn("buntingCodegen { packageNam } isn't a property", text)
        self.assertIn("property table lacks seedConfig; lists seedDir", text)
        self.assertEqual(len(self.report.problems), 5, text)

    def test_bootstrap_table_matches_decoded_keys(self):
        swift = self.swift_repo()
        write(self.docs, "developers/swift/installation.md", "\n".join([
            "# Installation", "",
            "| Key | Description |", "|---|---|",
            "| `endpoint_url` | URL |", "| `fetch_policy.min_interval_seconds` | Interval |", "",
        ]))
        check_facts.check_bootstrap_keys({"swift": swift}, self.docs, self.report)
        text = self.messages()
        self.assertIn("lists `min_interval_seconds`, which", text)
        self.assertEqual(len(self.report.problems), 1, text)

    def test_env_defaults_and_admin_only_routes(self):
        write(self.docs, "developers/admin/configuration.md", "# Config\n\n| Variable | Required | Default | Use |\n|---|---|---|---|\n| `S3_REGION` | No | `us-east-1` | region |\n")
        write(self.admin, "src/lib/storage.ts", "const r = env.S3_REGION ?? 'eu-west-1';\n")
        write(self.docs, "reference/admin-api.md", "\n".join([
            "# API", "", "| Route | Admin-only methods |", "|---|---|", "| `/api/crypto/test` | `POST` |", "",
            "### POST /api/config/publish", "", "**Admin only.** Publish.", "",
            "### GET /api/flags", "", "List flags.", "",
            "### POST /api/crypto/test", "", "**Admin only.** Test.", "",
        ]))
        write(self.admin, "src/app/api/config/publish/route.ts", "export async function POST(req) {\n  return go(req);\n}\n")
        write(self.admin, "src/app/api/flags/route.ts", "export async function GET(req) {\n  await requireAdmin(req.headers);\n}\n")
        write(self.admin, "src/app/api/crypto/test/route.ts",
              "async function guard(req) { return requireAdmin(req.headers); }\nexport async function POST(req) { await guard(req); }\n")
        check_facts.check_admin_env_defaults(self.admin, self.docs, self.report)
        check_facts.check_admin_authz(self.admin, self.docs, self.report)
        text = self.messages()
        self.assertIn("S3_REGION defaults to 'eu-west-1'", text)
        self.assertIn("marks POST /api/config/publish **Admin only**, but its handler doesn't call requireAdmin", text)
        self.assertIn("GET /api/flags requires the admin role (requireAdmin)", text)
        self.assertIn("GET /api/flags requires the admin role, but the admin-only table", text)
        self.assertEqual(len(self.report.problems), 4, text)

    def test_compose_and_ternary_defaults(self):
        write(self.docs, "developers/admin/configuration.md", "\n".join([
            "# Config", "", "| Variable | Required | Default | Use |", "|---|---|---|---|",
            "| `LOG_LEVEL` | No | `info` | level |",
            "| `BACKUP_KEEP_DAYS` | No | `7` | days |",
            "| `SITE_ADDRESS` | No | None | domain |", "",
        ]))
        write(self.admin, "src/lib/logger.ts", "const level =\n  process.env.LOG_LEVEL ??\n  (process.env.NODE_ENV === 'production' ? 'info' : 'debug');\n")
        write(self.admin, "deploy/compose.yaml", "x: ${BACKUP_KEEP_DAYS:-14}\ny: ${SITE_ADDRESS:?Set SITE_ADDRESS}\n")
        check_facts.check_admin_env_defaults(self.admin, self.docs, self.report)
        text = self.messages()
        self.assertIn("LOG_LEVEL defaults to 'debug' in src/lib/logger.ts", text)
        self.assertIn("BACKUP_KEEP_DAYS defaults to '14' in deploy/compose.yaml", text)
        self.assertIn("refuses to start without SITE_ADDRESS", text)
        self.assertEqual(len(self.report.problems), 3, text)

    def test_admin_only_table_and_public_routes(self):
        write(self.docs, "reference/admin-api.md", "\n".join([
            "# API", "", "Every route except `/api/auth/*` and `/api/status` requires a signed-in identity.", "",
            "| Route | Admin-only methods |", "|---|---|", "| `/api/flags` | `POST` |", "",
            "### GET /api/flags", "", "List.", "", "### POST /api/flags", "", "**Admin only.** Create.", "",
            "### DELETE /api/apps/{id}", "", "Delete.", "",
        ]))
        write(self.admin, "src/app/api/flags/route.ts", "export async function GET() {}\nexport async function POST(req) { await requireAdmin(req.headers); }\n")
        write(self.admin, "src/app/api/apps/[id]/route.ts", "export async function DELETE(req) { await requireAdmin(req.headers); }\n")
        write(self.admin, "src/middleware.ts", "\n".join([
            "if (pathname.startsWith('/api/config/publish')) { limit(); }",
            "if (pathname.startsWith('/api/auth') || pathname.startsWith('/api/health') || pathname === '/') {",
            "  return NextResponse.next();", "}",
        ]))
        check_facts.check_admin_authz(self.admin, self.docs, self.report)
        check_facts.check_admin_public(self.admin, self.docs, self.report)
        text = self.messages()
        self.assertIn("DELETE /api/apps/{id} requires the admin role (requireAdmin), but", text)
        self.assertIn("DELETE /api/apps/{id} requires the admin role, but the admin-only table", text)
        self.assertIn("lets /api/health through without signing in", text)
        self.assertIn("says /api/status needs no sign-in", text)
        self.assertEqual(len(self.report.problems), 4, text)

    def test_code_strings_and_quoted_messages(self):
        swift = Path(self.tmp.name) / "swift"
        android = Path(self.tmp.name) / "android"
        write(swift, "Sources/BuntingVerify/PublicKeyInfo.swift", 'public static let headerName = "x-bunting-signature"\nlog("Bunting could not load the seed file")\n')
        write(swift, "Sources/Bunting/Support/Logging.swift", 'static let core = Logger(subsystem: "com.bunting.sdk", category: "core")\n')
        write(android, "bunting-verify/src/main/kotlin/com/bunting/verify/PublicKeyInfo.kt", 'const val HEADER_NAME: String = "x-bunting-signature"\n')
        write(self.admin, "src/app/api/x/route.ts", "return json({ error: 'Rate limit exceeded' }, { headers: { 'Cache-Control': 'private, no-cache' } });\nlogger.error('Error publishing config');\n")
        write(self.docs, "reference/troubleshooting.md", "\n".join([
            "# Troubleshooting", "",
            "The CDN sets `X-Bunting-Signature`; some set `x-bunting-sig-signature`.",
            "Logs use the subsystem `com.bunting.log`; your app's `Logger(subsystem: \"com.example\")` isn't checked.",
            "Look for `Error publishing config` or `Bunting could not load the seed file`.",
            "Look for `Failed to publish the thing`, or `Failed to prepare server` from Next.js.",
            "Not a message: `Cache-Control: private, no-cache`. Too short: `Invalid AUTH_MODE`.",
            'It answers `{ "error": "Rate limit exceeded" }` or `{ "error": "Slow down" }`.',
        ]))
        repos = {"admin": self.admin, "swift": swift, "android": android}
        rules = [r for r in check_facts.rules.CODE_STRINGS if r["label"] in {"signature response header", "Swift SDK's log subsystem"}]
        with mock.patch.object(check_facts.rules, "CODE_STRINGS", rules):
            check_facts.check_code_strings(repos, self.docs, self.report)
        check_facts.check_messages(repos, self.docs, self.report)
        text = self.messages()
        self.assertIn("says 'x-bunting-sig-signature' for the signature response header", text)
        self.assertIn("quotes 'Failed to publish the thing'", text)
        self.assertIn("quotes 'Slow down'", text)
        self.assertIn("says 'com.bunting.log' for the Swift SDK's log subsystem", text)
        self.assertEqual(len(self.report.problems), 4, text)

    def test_problem_keys_ignore_line_numbers(self):
        key = check_facts.problem_key
        self.assertEqual(key("defaults", "docs/a.md:12: states X"), key("defaults", "docs/a.md:40: states X"))
        self.assertNotEqual(key("defaults", "docs/a.md:12: states X"), key("defaults", "docs/a.md:12: states Y"))
        # A refactor that moves an undocumented read to another file is the same problem.
        self.assertEqual(key("admin-env", "X is read in src/lib/a.ts but is not in developers/admin/configuration.md"),
                         key("admin-env", "X is read in src/app/api/[id]/b.tsx but is not in developers/admin/configuration.md"))
        # Different link targets stay different problems.
        self.assertNotEqual(key("github-links", "docs/a.md: links to Bunting-Admin/src/lib/old.ts, which doesn't exist on that branch"),
                            key("github-links", "docs/a.md: links to Bunting-Admin/src/lib/bucketing.ts, which doesn't exist on that branch"))
        self.assertNotEqual(key("defaults", "no match for X in Bunting-Admin/src/lib/bootstrap.ts"),
                            key("defaults", "no match for X in Bunting-Admin/src/app/api/bootstrap/plist/route.ts"))

    def test_fetch_once_remembers_failures(self):
        import urllib.error
        calls = []

        def flaky(number):
            calls.append(number)
            if len(calls) == 1:
                raise urllib.error.URLError("blip")
            return {"number": number}
        fetch = docs_gate.fetch_once(flaky)
        with self.assertRaises(urllib.error.URLError):
            fetch("1")
        with self.assertRaises(urllib.error.URLError):
            fetch("1")
        self.assertEqual(calls, ["1"])

    def test_test_code_is_not_product_code(self):
        rx = check_facts.TEST_PATH_RE
        for rel in ("tests/unit/a.test.ts", "e2e/smoke.spec.ts", "Tests/BuntingTests/A.swift", "bunting/src/test/kotlin/A.kt"):
            self.assertTrue(rx.search(rel), rel)
        for rel in ("src/app/api/tests/route.ts", "src/components/features/tests/test-form.tsx", "src/app/api/crypto/test/route.ts"):
            self.assertFalse(rx.search(rel), rel)

    def test_github_links_must_resolve(self):
        write(self.docs, "reference/code.md", "\n".join([
            "# Code",
            "[ok](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/storage.ts)",
            "[gone](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/src/lib/removed.ts).",
            "[unchecked](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/Nope.swift)",
        ]))
        check_facts.check_github_links({"admin": self.admin}, self.docs.parent, self.report)
        text = self.messages()
        self.assertIn("links to Bunting-Admin/src/lib/removed.ts", text)
        self.assertEqual(len(self.report.problems), 1, text)

    def test_links(self):
        base = check_facts.rules.SITE_BASE
        write(self.admin, "README.md", "\n".join([
            "[ok](src/lib/storage.ts)",
            "[outside](../elsewhere/docs.md)",
            "[missing](docs/nope.md)",
            f"[root]({base})",
            f"[good]({base}latest/reference/config-artifact/#bucketing)",
            f"[unversioned]({base}reference/config-artifact/)",
            f"[no page]({base}latest/reference/nope/)",
            f"[no anchor]({base}latest/reference/config-artifact/#nope)",
            f"[dev]({base}dev/reference/config-artifact/)",
        ]))
        check_facts.check_repo_links("admin", self.admin, check_facts.Site(self.docs), self.report)
        text = self.messages()
        self.assertIn("../elsewhere/docs.md leaves the repository", text)
        self.assertIn("docs/nope.md does not exist", text)
        self.assertIn("must include a version", text)
        self.assertIn("is not a page in the docs", text)
        self.assertIn("has no #nope anchor", text)
        self.assertIn("links the unreleased docs", text)
        self.assertEqual(len(self.report.problems), 6, text)


class LintTests(unittest.TestCase):
    def test_lint_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = write(tmp, "docs/page.md", "# Page\n\nThe behaviour — TODO.\n\n```\nbehaviour in code is fine\n```\n\nAND/OR logic.\n")
            problems = [m for _, _, m in lint_docs.lint_file(page, "docs/page.md")]
        joined = "\n".join(problems)
        self.assertIn("em dash", joined)
        self.assertIn('"behaviour"', joined)
        self.assertIn("TODO", joined)
        self.assertIn("AND-only", joined)
        self.assertEqual(len(problems), 4, joined)

    def test_heading_case(self):
        good = [
            "## Rotate a signing key",
            "## DD-001: Offline-first architecture",
            "### `fetch-config` fails with \"Operation not permitted\"",
            "## Deploy behind CloudFront with Lambda@Edge",
            "### Swift SDK and SwiftUI previews in S3",
            "## Run an A/B test",
        ]
        bad = ["## Rotate a Signing Key", "### The Docs Workflow"]
        for heading in good:
            self.assertIsNone(lint_docs.sentence_case_problem(heading.lstrip("# ")), heading)
        for heading in bad:
            self.assertIsNotNone(lint_docs.sentence_case_problem(heading.lstrip("# ")), heading)
        self.assertIsNone(lint_docs.title_case_problem("Config Artifact (config.json)"))
        self.assertIsNone(lint_docs.title_case_problem("Turn a Feature On or Off"))
        self.assertIsNone(lint_docs.title_case_problem("Run an A/B Test"))
        self.assertIsNotNone(lint_docs.title_case_problem("Rotate a signing key"))


class ReleaseTests(unittest.TestCase):
    MATRIX = (
        "# Compatibility\n\n## Release matrix\n\n"
        "| Product release | Admin | Swift SDK | Android SDK | `schema_version` | Conformance bundle | Fingerprint `fmt` |\n"
        "|---|---|---|---|---|---|---|\n"
        "| 1.0 | 1.0.0 | 1.0.0 | 1.0.0, 1.0.1 | 1 | `2026-10-17.2` | 1 |\n"
    )

    def run_check(self, tag, missing=()):
        seen = []

        def record(kind):
            def fn(*args):
                seen.append((kind, args))
                return not any(m in " ".join(args) for m in missing)
            return fn

        with tempfile.TemporaryDirectory() as root:
            page = Path(root) / "docs" / "reference" / "compatibility.md"
            page.parent.mkdir(parents=True)
            page.write_text(self.MATRIX)
            checks = {k: record(k) for k in ("tag", "image", "url")}
            return check_release.check(root, tag, checks), seen

    def test_released_row_passes(self):
        problems, seen = self.run_check("v1.0")
        self.assertEqual(problems, [])
        self.assertIn(("tag", ("Bunting-Admin", "v1.0.0")), seen)
        self.assertIn(("tag", ("Bunting-Swift", "1.0.0")), seen)
        self.assertIn(("tag", ("Bunting-Android", "v1.0.1")), seen)
        self.assertIn(("image", ("1.0.0",)), seen)
        self.assertTrue(any(k == "url" and "bunting-android-1.0.1.pom" in a[0] for k, a in seen))
        self.assertTrue(any(k == "url" and "codegen.gradle.plugin-1.0.1.pom" in a[0] for k, a in seen))

    def test_patch_tag_uses_release_row(self):
        problems, _ = self.run_check("v1.0.1")
        self.assertEqual(problems, [])

    def test_unreleased_component_fails(self):
        problems, _ = self.run_check("v1.0", missing=("v1.0.1",))
        self.assertEqual(problems, ["Bunting-Android tag v1.0.1 doesn't exist yet"])

    def test_missing_row_fails(self):
        problems, _ = self.run_check("v2.0")
        self.assertIn("no release matrix row for 2.0", problems[0])

    def test_not_a_release_tag(self):
        problems, _ = self.run_check("docs-preview")
        self.assertIn("isn't a docs release tag", problems[0])


if __name__ == "__main__":
    unittest.main()
