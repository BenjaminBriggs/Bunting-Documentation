#!/usr/bin/env python3
"""Check that the documentation agrees with the code.

The docs site is the single source of truth for product documentation, so the
facts it states about the code are checked against the code itself:

  admin-env      every environment variable the admin reads is in
                 developers/admin/configuration.md, and every variable in that
                 table exists in the admin repository (the deploy bundle's
                 compose files count); literal fallbacks (env.X ?? 'value',
                 a ternary of two literals, ${X:-value}) match the table's
                 Default column, and ${X:?message} variables are Required.
  admin-api      every route handler in src/app/api has an
                 "### METHOD /api/path" heading in the Admin API reference, and
                 every such heading has a handler.
  admin-authz    handlers that call requireAdmin are exactly the routes the
                 Admin API marks **Admin only**, and exactly the rows of its
                 admin-only table.
  admin-public   the /api prefixes the middleware serves without sign-in are
                 the ones the Admin API's Authentication section names.
  admin-version  the package.json version is in the release matrix on
                 reference/compatibility.md.
  defaults       defaults the docs state (fetch policy, publish rate limit)
                 match the values in code (rules in docs_rules.CODE_DEFAULTS).
  strings        strings defined in code that the docs quote, such as the
                 signature header and the bootstrap file names
                 (docs_rules.CODE_STRINGS); quoted Cache-Control values; the
                 security headers table against next.config.js.
  messages       log and error messages the docs quote exist in the code,
                 unless docs_rules.EXTERNAL_MESSAGES says another program
                 prints them.
  bundle         each repository's conformance bundle version is in the release
                 matrix; in full mode, all three repositories agree.
  android        Maven coordinates, the Gradle plugin id and version, and minSdk
                 match the Android build.
  swift          the package URL and version in install snippets, and the
                 minimum platforms in the release matrix, match Package.swift.
  platforms      every other list of minimum platforms matches the manifests.
  symbols        SDK methods called, and properties read, in the docs' Swift
                 and Kotlin snippets (and Bunting.shared.x / Bunting.instance.x
                 in inline code, the status-properties table and the
                 BuntingState field list) are public on the facade, with
                 matching Swift argument labels and Kotlin parameter names;
                 SDK types created in snippets have a public initializer (or
                 constructor, or Compose function) with those labels or
                 names; event callbacks match the delegate protocol or
                 listener; properties set in a buntingCodegen { } block, and
                 the page's Property table, match the Gradle extension.
  bootstrap      each installation page's bootstrap table lists exactly the
                 keys the SDK decodes.
  github-links   links to https://github.com/BenjaminBriggs/<Repo>/blob|tree/main
                 point at files that exist.
  links, text    in each code repository: relative links stay inside it and
                 point at files that exist; links to the docs site name a
                 version and point at a page and anchor that exist in that
                 version; no placeholder URLs or stale claims (docs and code
                 comments alike).

Usage:
  check_facts.py --docs DOCS --admin A --swift S --android D [--site-dir SITE]
  check_facts.py --docs DOCS --admin A --scope admin        # one repo vs the docs

--scope limits the run to checks between one code repository and the docs,
which is what each code repository's Docs gate runs. Without it, every check
runs, including cross-repository ones (the nightly drift check).
--json writes the problems to a file; --baseline FILE (a --json file from the
base branch) reports problems that already fail there without failing on them,
so a pull request only fails for problems it introduces.
--site-dir points at a built site (mkdocs build -d SITE) so anchors on the
working-tree site are checked against the real HTML ids; without it, anchors
are derived from the Markdown headings (the same ids, see test_scripts.py).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docs_rules as rules  # noqa: E402

HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD")
TEXT_SUFFIXES = {
    ".md", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".swift", ".kt", ".kts",
    ".yml", ".yaml", ".json", ".sh", ".toml", ".properties", ".plist", ".txt",
}
SOURCE_SUFFIXES = {".ts", ".tsx", ".js", ".mjs", ".swift", ".kt", ".kts"}
GITHUB_REPOS = {
    "admin": "Bunting-Admin",
    "swift": "Bunting-Swift",
    "android": "Bunting-Android",
    "docs": "Bunting-Documentation",
}


class Report:
    def __init__(self):
        self.problems = []
        self.passed = []

    def error(self, check, message):
        self.problems.append((check, message))

    def ok(self, check, message):
        self.passed.append((check, message))


# --------------------------------------------------------------------------
# Helpers


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def tracked_files(repo):
    """Files tracked by git in repo (falls back to a walk without .git)."""
    result = git(repo, "ls-files", "-z") if (repo / ".git").exists() else None
    if result is not None and result.returncode == 0:
        return [repo / f for f in result.stdout.split("\0") if f and (repo / f).is_file()]
    skip = {".git", "node_modules", ".build", "build", ".next", "site", ".gradle"}
    files = []
    for root, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in skip]
        files.extend(Path(root) / n for n in names)
    return files


def read(path):
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return ""


def slugify(text):
    """Python-Markdown's toc slugify, applied to a Markdown heading."""
    text = re.sub(r"\{#([^}]+)\}\s*$", "", text)  # explicit ids handled separately
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)  # links -> text
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("`", "").replace("**", "").replace("__", "")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "-", text)


def markdown_anchors(text):
    anchors, seen, in_fence = set(), {}, False
    for line in text.splitlines():
        if re.match(r"^\s*(```|~~~)", line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
        if not m:
            continue
        explicit = re.search(r"\{#([^}\s]+)[^}]*\}\s*$", m.group(1))
        if explicit:
            anchors.add(explicit.group(1))
            continue
        slug = slugify(m.group(1))
        if slug in seen:
            seen[slug] += 1
            slug = f"{slug}_{seen[slug]}"
        else:
            seen[slug] = 0
        anchors.add(slug)
    anchors.update(re.findall(r'\bid="([^"]+)"', text))
    return anchors


def code_blocks(text):
    """Yield (language, body) for each fenced code block, content tabs included."""
    for m in re.finditer(r"^[ \t]*(```|~~~)[ \t]*([\w+-]*)[^\n]*\n(.*?)^[ \t]*\1", text, re.MULTILINE | re.DOTALL):
        yield m.group(2).lower(), m.group(3)


class _IdCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == "id" and value:
                self.ids.add(value)


class Site:
    """Resolves versioned docs-site URLs to pages and anchors.

    /dev/ is the working tree. /X.Y/ is the newest vX.Y (or vX.Y.Z) tag.
    /latest/ is the newest release tag or the working tree: a code change may
    link a page its docs pull request adds, which /latest/ serves from the next
    release. Before the first release, /latest/ is the working tree.
    """

    MISSING = object()

    def __init__(self, docs_dir, site_dir=None):
        self.docs = docs_dir
        self.repo = docs_dir.parent
        self.site_dir = site_dir
        self._anchors = {}
        self._tags = None

    def _release_tags(self):
        if self._tags is None:
            out = git(self.repo, "tag", "-l", "v*").stdout if (self.repo / ".git").exists() else ""
            tags = []
            for tag in out.split():
                m = re.fullmatch(r"v(\d+)\.(\d+)(?:\.(\d+))?", tag)
                if m:
                    tags.append(((int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)), tag))
            self._tags = sorted(tags)
        return self._tags

    def ref_for(self, version):
        if version == "dev":
            return None
        tags = self._release_tags()
        if version == "latest":
            return tags[-1][1] if tags else None
        major, minor = (int(p) for p in version.split("."))
        matching = [tag for key, tag in tags if key[:2] == (major, minor)]
        return matching[-1] if matching else self.MISSING

    def refs_for(self, version):
        """The refs a link to this version may resolve against, in order."""
        if version == "latest":
            tags = self._release_tags()
            return [tags[-1][1], None] if tags else [None]
        return [self.ref_for(version)]

    def _text(self, page, ref):
        if ref is None:
            return read(self.docs / page)
        result = git(self.repo, "show", f"{ref}:docs/{page}")
        return result.stdout if result.returncode == 0 else None

    def page_for(self, path, ref=None):
        path = path.strip("/")
        candidates = [f"{path}.md", f"{path}/index.md"] if path else ["index.md"]
        for c in candidates:
            if ref is None and (self.docs / c).is_file():
                return c
            if ref is not None and git(self.repo, "cat-file", "-e", f"{ref}:docs/{c}").returncode == 0:
                return c
        return None

    def anchors(self, page, ref=None):
        key = (page, ref)
        if key not in self._anchors:
            ids = None
            if ref is None and self.site_dir:
                html_rel = "index.html" if page == "index.md" else (
                    page[: -len("/index.md")] + "/index.html" if page.endswith("/index.md")
                    else page[: -len(".md")] + "/index.html"
                )
                html = self.site_dir / html_rel
                if html.is_file():
                    collector = _IdCollector()
                    collector.feed(read(html))
                    ids = collector.ids
            if ids is None:
                ids = markdown_anchors(self._text(page, ref) or "")
            self._anchors[key] = ids
        return self._anchors[key]


def compat_matrix(docs_dir):
    """Rows of the release matrix on reference/compatibility.md as dicts."""
    text = read(docs_dir / "reference" / "compatibility.md")
    rows, header = [], None
    for line in text.splitlines():
        if not line.startswith("|"):
            if header and rows:
                break
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            if any("Conformance" in c for c in cells):
                header = cells
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        rows.append(dict(zip(header, cells)))
    return text, rows


def column(rows, name):
    """Values in a matrix column. A cell may list several versions, comma
    separated (a patch release adds its version to the release's row)."""
    for row in rows:
        for key, value in row.items():
            if key.lower().startswith(name.lower()):
                for item in value.split(","):
                    if item.strip("` "):
                        yield item.strip("` ")


def site_pages(docs):
    return [(p, p.relative_to(docs.parent).as_posix()) for p in sorted(docs.rglob("*.md"))]


def repo_markdown(name, repo):
    return [(p, f"{GITHUB_REPOS[name]}/{p.relative_to(repo).as_posix()}") for p in tracked_files(repo) if p.suffix == ".md"]


# --------------------------------------------------------------------------
# Admin


ENV_ACCESS_RE = re.compile(
    r"\b(?:process\.env|env)\??\.([A-Z][A-Z0-9_]+)\b"
    r"|\b(?:process\.env|env)\[['\"]([A-Z][A-Z0-9_]+)['\"]\]"
)
ENV_DESTRUCTURE_RE = re.compile(r"\{([^{}]*)\}\s*=\s*process\.env\b")
ENV_DYNAMIC_RE = re.compile(r"\b(?:process\.env|env)\[(?!['\"])")
ENV_LITERAL_RE = re.compile(r"['\"]([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)['\"]")


COMPOSE_VAR_RE = re.compile(r"\$\{([A-Z][A-Z0-9_]+)(?:(:?[-?])([^}$]*))?\}")


def compose_files(admin):
    """The deploy bundle's compose file. docker-compose.yml at the root and
    deploy/compose.local.yaml are for development and smoke tests, aren't
    shipped in the bundle, and aren't documented as configuration."""
    path = admin / "deploy" / "compose.yaml"
    return [path] if path.exists() else []


def admin_env_vars(admin):
    found = {}
    for path in tracked_files(admin):
        rel = path.relative_to(admin).as_posix()
        if path.suffix not in {".ts", ".tsx", ".js", ".mjs", ".cjs"}:
            continue
        if rel.startswith(("tests/", "e2e/", "docs/", "playwright")) or ".test." in rel or ".spec." in rel:
            continue  # tests and their runner configs (playwright*.config.ts)
        text = read(path)
        names = [m.group(1) or m.group(2) for m in ENV_ACCESS_RE.finditer(text)]
        for group in ENV_DESTRUCTURE_RE.findall(text):
            names += [item.split(":")[0].split("=")[0].strip() for item in group.split(",")]
        if ENV_DYNAMIC_RE.search(text):
            # Names read through a variable: count every SCREAMING_SNAKE string
            # literal in the file as a variable it may read.
            names += ENV_LITERAL_RE.findall(text)
        for name in names:
            if re.fullmatch(r"[A-Z][A-Z0-9_]+", name) and not rules.INTERNAL_ENV.match(name):
                found.setdefault(name, rel)
    # Variables operators set for the compose bundle.
    for path in compose_files(admin):
        for m in COMPOSE_VAR_RE.finditer(read(path)):
            if not rules.INTERNAL_ENV.match(m.group(1)):
                found.setdefault(m.group(1), path.relative_to(admin).as_posix())
    for line in read(admin / "deploy" / ".env.example").splitlines():
        m = re.match(r"^#?\s*([A-Z][A-Z0-9_]+)=", line)
        if m and not rules.INTERNAL_ENV.match(m.group(1)):
            found.setdefault(m.group(1), "deploy/.env.example")
    return found


def check_admin_env(admin, docs, report):
    page = docs / "developers" / "admin" / "configuration.md"
    text = read(page)
    documented = set(re.findall(r"^\|\s*`([A-Z][A-Z0-9_]+)`", text, re.MULTILINE))
    in_code = admin_env_vars(admin)
    for name, where in sorted(in_code.items()):
        if name not in documented:
            report.error("admin-env", f"{name} is read in {where} but is not in developers/admin/configuration.md")
    # What can read a variable: code and config, not prose (a CHANGELOG line
    # "Removed X" doesn't keep X alive) and not tests.
    corpus = "\n".join(
        read(p) for p in tracked_files(admin)
        if not p.relative_to(admin).as_posix().startswith(("docs/", "tests/", "e2e/"))
        and ".test." not in p.name and ".spec." not in p.name
        and (p.suffix in (TEXT_SUFFIXES - {".md"}) | {"", ".example", ".env"}
             or p.name in {"Dockerfile", "Caddyfile", ".env.example", "local.env"})
    )
    for name in sorted(documented):
        if name in rules.EXTERNAL_ENV:
            continue
        if not re.search(rf"\b{name}\b", corpus):
            report.error("admin-env", f"{name} is in the configuration table but nothing in the admin repository uses it")
    report.ok("admin-env", f"{len(in_code)} variables in code, {len(documented)} documented")


ENV_DEFAULT_RE = re.compile(r"\b(?:process\.env|env)\??\.([A-Z][A-Z0-9_]+)\s*(?:\?\?|\|\|)\s*(?:'([^']+)'|\"([^\"]+)\"|(\d[\d_]*)\b)")
# env.X ?? (condition ? 'a' : 'b'): the Default column must show both values.
ENV_TERNARY_DEFAULT_RE = re.compile(r"\b(?:process\.env|env)\??\.([A-Z][A-Z0-9_]+)\s*(?:\?\?|\|\|)\s*\(?(?:[^;?'\"]|'[^']*'|\"[^\"]*\")*\?\s*['\"]([^'\"]+)['\"]\s*:\s*['\"]([^'\"]+)['\"]")


def check_admin_env_defaults(admin, docs, report):
    """A variable read with a literal fallback (env.X ?? 'value', or a
    ternary of two literals) shows that value in the Default column of the
    configuration table; so does a compose default (${X:-value}). A variable
    the deploy bundle requires (${X:?message}) is marked Required."""
    table, required = {}, {}
    for line in read(docs / "developers" / "admin" / "configuration.md").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        m = re.fullmatch(r"`([A-Z][A-Z0-9_]+)`", cells[0]) if line.startswith("|") and len(cells) >= 3 else None
        if m:
            table[m.group(1)] = cells[2]
            required[m.group(1)] = cells[1]
    defaults = []  # (name, [values the Default column must show], file)
    for path in tracked_files(admin):
        rel = path.relative_to(admin).as_posix()
        if path.suffix not in {".ts", ".tsx", ".js", ".mjs", ".cjs"} or rel.startswith(("tests/", "e2e/", "playwright")) or ".test." in rel:
            continue
        text = read(path)
        for m in ENV_DEFAULT_RE.finditer(text):
            defaults.append((m.group(1), [next(g for g in m.groups()[1:] if g)], rel))
        for m in ENV_TERNARY_DEFAULT_RE.finditer(text):
            defaults.append((m.group(1), [m.group(2), m.group(3)], rel))
    for path in compose_files(admin):
        rel = path.relative_to(admin).as_posix()
        for m in COMPOSE_VAR_RE.finditer(read(path)):
            name, op, value = m.groups()
            if op in {":-", "-"} and value:
                defaults.append((name, [value], rel))
            elif op in {":?", "?"} and name in required and not required[name].startswith("Yes"):
                report.error("admin-env", f"{rel} refuses to start without {name}, but the configuration table's Required column says {required[name]!r}")
    checked = 0
    for name, values, rel in defaults:
        if name not in table:
            continue  # admin-env reports variables missing from the table
        checked += 1
        shown = {v.replace("_", "") for v in re.findall(r"`([^`]+)`", table[name])}
        for value in values:
            if value.replace("_", "") not in shown:
                report.error("admin-env", f"{name} defaults to {value!r} in {rel}, but the configuration table's Default column says {table[name]!r}")
    report.ok("admin-env", f"{checked} literal defaults match the configuration table")


ADMIN_ONLY_RE = re.compile(r"^\*\*Admin only")


def handler_segments(text):
    """{METHOD: source of that handler} for a route file: from each exported
    handler to the next export."""
    code = blank_strings_and_comments(text)
    starts = []
    for regex in ROUTE_EXPORT_RES:
        starts += [(m.start(), m.group(1)) for m in regex.finditer(code)]
    starts.sort()
    segments = {}
    for i, (start, method) in enumerate(starts):
        nxt = code.find("\nexport ", start + 1)
        end = min(x for x in (starts[i + 1][0] if i + 1 < len(starts) else len(code), nxt if nxt != -1 else len(code)))
        segments[method] = code[start:end]
    return segments


def check_admin_authz(admin, docs, report):
    """Handlers that call requireAdmin are the ones the Admin API marks
    **Admin only**, and the reverse."""
    page = read(docs / "reference" / "admin-api.md")
    summary = {
        (method, route)
        for route, methods in admin_only_table(page)
        for method in re.findall(r"`([A-Z]+)`", methods)
    }
    sections, current = {}, None
    for line in page.splitlines():
        m = re.match(r"^###\s+([A-Z]+)\s+(/api/\S+)", line)
        if m:
            current = (m.group(1), m.group(2))
            sections[current] = None
        elif line.startswith("#"):
            current = None
        elif current and sections[current] is None and line.strip():
            sections[current] = bool(ADMIN_ONLY_RE.match(line.strip()))
    checked, guarded = 0, set()
    for path in sorted((admin / "src" / "app" / "api").rglob("route.ts")):
        route = route_path(path.relative_to(admin).as_posix())
        text = read(path)
        # Local helpers that call requireAdmin (a guard function) count too.
        code = blank_strings_and_comments(text)
        guards = ["requireAdmin"]
        for m in re.finditer(r"(?<!export )(?:async\s+)?function\s+(\w+)\s*\(", code):
            brace = code.find("{", m.end())
            if brace != -1 and "requireAdmin(" in code[brace: matching(code, brace, "{", "}")]:
                guards.append(m.group(1))
        for method, source in handler_segments(text).items():
            in_code = any(re.search(rf"\b{g}\(", source) for g in guards)
            if in_code:
                guarded.add((method, route))
            documented = sections.get((method, route))
            if documented is None:
                continue  # admin-api reports undocumented routes
            checked += 1
            if in_code and not documented:
                report.error("admin-authz", f"{method} {route} requires the admin role (requireAdmin), but reference/admin-api.md doesn't start its section with **Admin only**")
            if documented and not in_code:
                report.error("admin-authz", f"reference/admin-api.md marks {method} {route} **Admin only**, but its handler doesn't call requireAdmin")
    for method, route in sorted(guarded - summary):
        report.error("admin-authz", f"{method} {route} requires the admin role, but the admin-only table in reference/admin-api.md (Authorization) doesn't list it")
    for method, route in sorted(summary - guarded):
        report.error("admin-authz", f"the admin-only table in reference/admin-api.md lists {method} {route}, but no handler for it calls requireAdmin")
    report.ok("admin-authz", f"{checked} handlers' admin-only status matches the Admin API reference")


def admin_only_table(page):
    """(route, methods cell) rows of the Authorization section's table."""
    rows, in_table = [], False
    for line in page.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else None
        if cells is None:
            in_table = False
        elif cells[:2] == ["Route", "Admin-only methods"]:
            in_table = True
        elif in_table and not set("".join(cells)) <= set("-: ") and len(cells) >= 2:
            rows.append((cells[0].strip("` "), cells[1]))
    return rows


PUBLIC_IF_RE = re.compile(r"\bif\s*\(")


def check_admin_public(admin, docs, report):
    """The /api prefixes the middleware lets through without a signed-in
    identity are the ones the Admin API's Authentication section names."""
    code = read(admin / "src" / "middleware.ts")
    public = set()
    for m in PUBLIC_IF_RE.finditer(code):
        open_paren = m.end() - 1
        close = matching(code, open_paren, "(", ")")
        if re.match(r"\s*\{\s*return\s+NextResponse\.next\(\)", code[close:]):
            public.update(re.findall(r"['\"](/api[^'\"]*)['\"]", code[open_paren:close]))
    page = read(docs / "reference" / "admin-api.md")
    m = re.search(r"^Every route except ([^\n]*?) requires", page, re.M)
    if not m:
        report.error("admin-public", "reference/admin-api.md (Authentication) no longer has the sentence 'Every route except ... requires a signed-in identity'")
        return
    documented = {p.rstrip("*").rstrip("/") for p in re.findall(r"`(/api[^`]*)`", m.group(1))}
    for path in sorted(public - documented):
        report.error("admin-public", f"src/middleware.ts lets {path} through without signing in, but reference/admin-api.md (Authentication) doesn't say so")
    for path in sorted(documented - public):
        report.error("admin-public", f"reference/admin-api.md (Authentication) says {path} needs no sign-in, but src/middleware.ts doesn't let it through")
    report.ok("admin-public", f"{len(public)} public API prefixes match the Admin API reference")


ROUTE_EXPORT_RES = [
    re.compile(r"export\s+(?:async\s+)?function\s+(" + "|".join(HTTP_METHODS) + r")\b"),
    re.compile(r"export\s+const\s+(" + "|".join(HTTP_METHODS) + r")\s*="),
]
ROUTE_DESTRUCTURE_RE = re.compile(r"export\s+const\s*\{([^}]*)\}\s*=")
ROUTE_REEXPORT_RE = re.compile(r"export\s*\{([^}]*)\}")


def route_path(rel):
    parts = rel.split("/")[2:-1]  # drop src/app and route.ts
    out = []
    for part in parts:
        if part.startswith("(") and part.endswith(")"):
            continue
        m = re.fullmatch(r"\[\[?(\.\.\.)?([^\]]+)\]?\]", part)
        out.append("{" + (m.group(1) or "") + m.group(2) + "}" if m else part)
    return "/" + "/".join(out)


def admin_routes(admin):
    routes = set()
    for path in sorted((admin / "src" / "app" / "api").rglob("route.ts")):
        text = read(path)
        methods = set()
        for regex in ROUTE_EXPORT_RES:
            methods.update(regex.findall(text))
        for regex in (ROUTE_DESTRUCTURE_RE, ROUTE_REEXPORT_RE):
            for group in regex.findall(text):
                for item in group.split(","):
                    name = item.split(" as ")[-1].strip()
                    if name in HTTP_METHODS:
                        methods.add(name)
        for method in methods:
            routes.add((method, route_path(path.relative_to(admin).as_posix())))
    return routes


def check_admin_api(admin, docs, report):
    heading = re.compile(r"^#{2,4}\s+`?(" + "|".join(HTTP_METHODS) + r")\s+(/api/[^\s`]*)`?\s*$", re.MULTILINE)
    documented = set()
    pages = sorted((docs / "reference").glob("admin-api*.md")) + sorted((docs / "reference" / "admin-api").glob("*.md"))
    for page in pages:
        documented.update(heading.findall(read(page)))
    in_code = admin_routes(admin)
    for method, path in sorted(in_code - documented, key=lambda r: (r[1], r[0])):
        report.error("admin-api", f"{method} {path} has a handler but no heading in reference/admin-api.md")
    for method, path in sorted(documented - in_code, key=lambda r: (r[1], r[0])):
        report.error("admin-api", f"{method} {path} is documented but has no handler in src/app/api")
    report.ok("admin-api", f"{len(in_code)} route handlers, {len(documented)} documented")


def check_admin_version(admin, docs, report):
    try:
        version = json.loads(read(admin / "package.json"))["version"]
    except (ValueError, KeyError):
        report.error("admin-version", "could not read the version from package.json")
        return
    _, rows = compat_matrix(docs)
    if version not in set(column(rows, "Admin")):
        report.error("admin-version", f"package.json version {version} is not in the Admin column of the release matrix on reference/compatibility.md")
    report.ok("admin-version", version)


def check_defaults(repos, docs, report):
    checked = 0
    for rule in rules.CODE_DEFAULTS:
        values = set()
        for component, rel, pattern, multiplier in rule["sources"]:
            if component not in repos:
                continue
            m = re.search(pattern, read(repos[component] / rel))
            if not m:
                report.error("defaults", f"{rule['label']}: no match for {pattern!r} in {GITHUB_REPOS[component]}/{rel}; update docs_rules.CODE_DEFAULTS")
                continue
            values.add(int(m.group(1)) * multiplier)
        if not values:
            continue
        if len(values) > 1:
            report.error("defaults", f"{rule['label']}: the code disagrees with itself ({sorted(values)}) across {[s[1] for s in rule['sources']]}")
            continue
        value = values.pop()
        match = all if rule.get("all_keywords") else any
        stated = 0
        for path, label_path in site_pages(docs):
            lines = read(path).splitlines()
            for number, line in enumerate(lines, start=1):
                if line.rstrip().endswith("</key>") and number < len(lines):
                    line += " " + lines[number].strip()  # a plist key and its value
                if not match(re.search(k, line, re.IGNORECASE) for k in rule["keywords"]):
                    continue
                for pattern, multiplier in rule["values"]:
                    for found in re.findall(pattern, line, re.IGNORECASE):
                        stated += 1
                        if int(found) * multiplier != value:
                            report.error("defaults", f"{label_path}:{number}: states the {rule['label']} as {found}, but the code's value is {value // multiplier if value % multiplier == 0 else value / multiplier} in those units")
        if stated == 0:
            report.error("defaults", f"no page states the {rule['label']}; keep docs_rules.CODE_DEFAULTS keywords in step with the docs")
        checked += 1
    report.ok("defaults", f"{checked} defaults checked")


def check_code_strings(repos, docs, report):
    """Strings the docs quote that are defined in code (docs_rules.CODE_STRINGS)."""
    checked = 0
    for rule in rules.CODE_STRINGS:
        values = {}
        for component, rel, pattern in rule["sources"]:
            if component not in repos:
                continue
            m = re.search(pattern, read(repos[component] / rel))
            if not m:
                report.error("strings", f"{rule['label']}: no match for {pattern!r} in {GITHUB_REPOS[component]}/{rel}; update docs_rules.CODE_STRINGS")
                continue
            values[f"{GITHUB_REPOS[component]}/{rel}"] = m.group(1)
        if not values:
            continue
        fold = (lambda v: v.lower()) if rule.get("ignore_case") else (lambda v: v)
        if len({fold(v) for v in values.values()}) > 1:
            report.error("strings", f"{rule['label']}: the code disagrees with itself: {values}")
            continue
        value = fold(next(iter(values.values())))
        flags = re.IGNORECASE if rule.get("ignore_case") else 0
        mentions = 0
        for path, label_path in site_pages(docs):
            for number, line in enumerate(read(path).splitlines(), start=1):
                for m in re.finditer(rule["mentions"], line, flags):
                    found = next((g for g in m.groups() if g), m.group(0))
                    if found in rule.get("except", ()):
                        continue
                    mentions += 1
                    if fold(found) != value:
                        report.error("strings", f"{label_path}:{number}: says {found!r} for the {rule['label']}, but the code uses {value!r}")
        if rule.get("required") and not mentions:
            report.error("strings", f"no page states the {rule['label']}; keep docs_rules.CODE_STRINGS mentions in step with the docs")
        checked += mentions
    if "admin" in repos:
        checked += check_cache_control(repos["admin"], docs, report)
        checked += check_security_headers(repos["admin"], docs, report)
    report.ok("strings", f"{checked} mentions of strings defined in code checked")


def check_security_headers(admin, docs, report):
    """The security headers table on production-deployment.md lists exactly
    the headers next.config.js sets, and a value quoted in backticks is the
    exact value set."""
    config = read(admin / "next.config.js")
    in_code = dict(re.findall(r"key:\s*'([\w-]+)',\s*value:\s*'([^']*)'", config))
    for name in re.findall(r"key:\s*'([\w-]+)',\s*value:\s*[A-Za-z_]\w*\s*\}", config):
        in_code.setdefault(name, None)  # built in code (the CSP): not compared
    label = "developers/admin/production-deployment.md"
    rows, in_table = {}, False
    for line in read(docs / "developers" / "admin" / "production-deployment.md").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else None
        if cells is None:
            in_table = False
        elif cells[:2] == ["Header", "Value"]:
            in_table = True
        elif in_table and not set("".join(cells)) <= set("-: "):
            value = re.match(r"`([^`]+)`", cells[1])
            rows[cells[0].strip("` ")] = value.group(1) if value else None
    for name, value in rows.items():
        if name not in in_code:
            report.error("strings", f"{label}: the security headers table lists {name}, which next.config.js doesn't set")
        elif value is not None and in_code[name] is not None and value != in_code[name]:
            report.error("strings", f"{label}: the security headers table gives {name} as {value!r}, but next.config.js sets {in_code[name]!r}")
    for name in sorted(set(in_code) - set(rows)):
        report.error("strings", f"next.config.js sets {name}, but the security headers table in {label} doesn't list it")
    return len(rows)


CACHE_CONTROL_RE = re.compile(r"`(?:Cache-Control:\s*)?((?:public|private|max-age=|no-cache|no-store)[^`]*)`")


def check_cache_control(admin, docs, report):
    """Every Cache-Control value the docs quote is one the admin sets."""
    code = "\n".join([read(p) for p in source_files(admin, ["src"], ".ts")] + [read(admin / "next.config.js")])
    checked = 0
    for path, label_path in site_pages(docs):
        for number, line in enumerate(read(path).splitlines(), start=1):
            if "max-age" not in line and "no-cache" not in line and "no-store" not in line:
                continue
            for value in CACHE_CONTROL_RE.findall(line):
                if ";" in value:
                    continue  # Strict-Transport-Security (directives separated by semicolons)
                checked += 1
                if f"'{value}'" not in code and f'"{value}"' not in code:
                    report.error("strings", f"{label_path}:{number}: quotes Cache-Control `{value}`, which the admin never sets")
    return checked


MESSAGE_SUFFIXES = {".ts", ".tsx", ".js", ".mjs", ".cjs", ".swift", ".kt", ".sh", ".prisma", ".yaml", ".yml"}
QUOTED_MESSAGE_RE = re.compile(r"`([A-Z][^`<>=\"{}\[\]/|*]{12,120})`")
ERROR_ENVELOPE_RE = re.compile(r'"error"\s*:\s*"([^"]+)"')
PAGE_COMPONENT = {"developers/admin/": "admin", "reference/admin-api.md": "admin", "getting-started/deploy-admin.md": "admin",
                  "developers/swift/": "swift", "developers/android/": "android"}


# Test code in each repository: admin tests/ and e2e/, Swift Tests/, Kotlin
# src/test/. Anchored to those roots, so product code under a path segment
# named "tests" (the admin's A/B tests feature) still counts as code.
TEST_PATH_RE = re.compile(r"^(tests|Tests|e2e)/|(^|/)src/test/|(^|/)__tests__/|\.test\.|\.spec\.")


def source_text(repo):
    parts = []
    for path in tracked_files(repo):
        rel = path.relative_to(repo).as_posix()
        if path.suffix in MESSAGE_SUFFIXES and not TEST_PATH_RE.search(rel) and not rel.startswith(".github/"):
            parts.append(read(path))
    return "\n".join(parts)


def check_messages(repos, docs, report):
    """Log and error messages the docs quote exist in the code, so people can
    search their logs for them. A backticked phrase of three or more words
    that starts with a capital counts as a message; so does every
    `"error": "..."` in an Admin API example. On a scoped run only the
    component's own pages (and, for the admin, error envelopes) are checked."""
    full = set(repos) == {"admin", "swift", "android"}
    sources = {name: source_text(repo) for name, repo in repos.items()}
    checked = 0

    def found(message):
        if message in rules.EXTERNAL_MESSAGES:
            return True
        longest = max(message.split(": "), key=len)
        return any(message in text or longest in text for text in sources.values())

    for path, label_path in site_pages(docs):
        rel = path.relative_to(docs).as_posix()
        owner = next((c for prefix, c in PAGE_COMPONENT.items() if rel.startswith(prefix)), None)
        text = read(path)
        prose = re.sub(r"```[\s\S]*?```", "", text)
        candidates = []
        if full or owner in repos:
            for m in QUOTED_MESSAGE_RE.finditer(prose):
                message = m.group(1).strip()
                words = message.split()
                if len(words) < 3 or (words[0].endswith(":") and "-" in words[0]) or re.search(r"\w\(", message):
                    continue  # not a sentence, an HTTP header (Cache-Control: ...), or a call
                candidates.append(message)
        if "admin" in repos:
            candidates += ERROR_ENVELOPE_RE.findall(text)
        for message in candidates:
            checked += 1
            if not found(message):
                report.error("messages", f"{label_path}: quotes {message!r}, which isn't in the code of {', '.join(GITHUB_REPOS[r] for r in sorted(repos))}. Fix the quote, or add it to EXTERNAL_MESSAGES in scripts/docs_rules.py if another program prints it")
    report.ok("messages", f"{checked} quoted messages found in the code")


# --------------------------------------------------------------------------
# Conformance bundle


BUNDLE_MANIFESTS = {
    "admin": "conformance/manifest.json",
    "swift": "Tests/BuntingTests/Conformance/manifest.json",
    "android": "bunting/src/test/resources/conformance/manifest.json",
}


def bundle_version(repo, component):
    try:
        return json.loads(read(repo / BUNDLE_MANIFESTS[component]))["version"]
    except (ValueError, KeyError):
        return None


def check_bundle(repos, docs, report, full):
    _, rows = compat_matrix(docs)
    listed = set(column(rows, "Conformance"))
    versions = {}
    for component, repo in repos.items():
        version = bundle_version(repo, component)
        if version is None:
            report.error("bundle", f"{component}: no conformance manifest at {BUNDLE_MANIFESTS[component]}")
            continue
        versions[component] = version
        if version not in listed:
            report.error("bundle", f"{component} is on conformance bundle {version}, which is not in the release matrix on reference/compatibility.md (lists {sorted(listed)})")
    if full and len(set(versions.values())) > 1:
        report.error("bundle", f"repositories disagree on the conformance bundle: {versions}")
    report.ok("bundle", f"bundle versions {versions}")


# --------------------------------------------------------------------------
# Android


def android_facts(android):
    props = read(android / "gradle.properties")
    version = re.search(r"^VERSION_NAME=(\S+)", props, re.MULTILINE)
    group = re.search(r"^GROUP=(\S+)", props, re.MULTILINE)
    plugin = re.search(r'id\s*=\s*"([\w.]+)"', read(android / "bunting-codegen-gradle" / "build.gradle.kts"))
    min_sdk = re.search(r"minSdk\s*=\s*(\d+)", read(android / "bunting-android" / "build.gradle.kts"))
    modules = {
        p.parent.name for p in android.glob("*/build.gradle.kts")
        if "vanniktech.maven.publish" in read(p)
    }
    return {
        "version": version and version.group(1),
        "group": group and group.group(1),
        "plugin": plugin and plugin.group(1),
        "min_sdk": min_sdk and min_sdk.group(1),
        "modules": modules,
    }


def check_android(android, docs, report):
    facts = android_facts(android)
    if not all(facts[k] for k in ("version", "group", "plugin", "min_sdk")):
        report.error("android", f"could not read the Android build facts: {facts}")
        return
    coord = re.compile(re.escape(facts["group"]) + r":([\w-]+):([0-9][\w.\-]*)")
    plugin_ref = re.compile(r'id\s*\(?\s*"(io\.github\.benjaminbriggs\.[\w.]+)"\s*\)?(?:\s*version\s*"([^"]+)")?')
    for path, label in site_pages(docs) + repo_markdown("android", android):
        text = read(path)
        for artifact, version in coord.findall(text):
            if artifact not in facts["modules"]:
                report.error("android", f"{label}: {facts['group']}:{artifact} is not a published module ({sorted(facts['modules'])})")
            if version != facts["version"]:
                report.error("android", f"{label}: {facts['group']}:{artifact}:{version} should be version {facts['version']} (gradle.properties VERSION_NAME)")
        for plugin_id, version in plugin_ref.findall(text):
            if plugin_id != facts["plugin"]:
                report.error("android", f"{label}: plugin id {plugin_id} should be {facts['plugin']}")
            if version and version != facts["version"]:
                report.error("android", f"{label}: plugin version {version} should be {facts['version']}")
    _, rows = compat_matrix(docs)
    if facts["version"] not in set(column(rows, "Android")):
        report.error("android", f"VERSION_NAME {facts['version']} is not in the Android column of the release matrix on reference/compatibility.md")
    report.ok("android", f"version {facts['version']}, plugin {facts['plugin']}, minSdk {facts['min_sdk']}")


# --------------------------------------------------------------------------
# Swift


SWIFT_URL = "https://github.com/BenjaminBriggs/Bunting-Swift"
APPLE_PLATFORMS = ("iOS", "macOS", "watchOS", "tvOS", "visionOS")


def swift_platforms(swift):
    found = re.findall(r"\.(iOS|macOS|watchOS|tvOS|visionOS)\(\.v(\d+)(?:_(\d+))?\)", read(swift / "Package.swift"))
    return {name: (int(major), int(minor or 0)) for name, major, minor in found}


def check_swift(swift, docs, report):
    _, rows = compat_matrix(docs)
    swift_versions = set(column(rows, "Swift"))
    package_ref = re.compile(r'\.package\(\s*url:\s*"([^"]+)"\s*,\s*(?:from:\s*"([^"]+)")?')
    for path, label in site_pages(docs) + repo_markdown("swift", swift):
        for url, version in package_ref.findall(read(path)):
            if "unting" not in url:
                continue
            if url.rstrip("/").removesuffix(".git") != SWIFT_URL:
                report.error("swift", f"{label}: package URL {url} should be {SWIFT_URL}")
            if version and version not in swift_versions:
                report.error("swift", f"{label}: from: \"{version}\" is not a Swift SDK version in the release matrix ({sorted(swift_versions)})")
    released = re.search(r"^##\s*\[?(\d+\.\d+\.\d+)\]?", read(swift / "CHANGELOG.md"), re.MULTILINE)
    if released and released.group(1) not in swift_versions:
        report.error("swift", f"CHANGELOG.md's latest release {released.group(1)} is not in the release matrix")
    report.ok("swift", f"matrix versions {sorted(swift_versions)}")


PLATFORM_MENTION_RE = re.compile(r"\b(" + "|".join(APPLE_PLATFORMS) + r")\s+(\d+)(?:\.(\d+))?\+?")
MIN_SDK_RE = re.compile(r"\bminSdk\b`?\s*[=:]?\s*`?(\d+)")


def check_platforms(repos, docs, report):
    """Every list of minimum platforms (a line naming three or more Apple
    platforms with versions) and every minSdk mention match the manifests."""
    apple = swift_platforms(repos["swift"]) if "swift" in repos else None
    min_sdk = android_facts(repos["android"])["min_sdk"] if "android" in repos else None
    sources = site_pages(docs)
    for name in ("swift", "android", "admin"):
        if name in repos:
            sources += repo_markdown(name, repos[name])
    lists = 0
    for path, label in sources:
        for number, line in enumerate(read(path).splitlines(), start=1):
            mentions = PLATFORM_MENTION_RE.findall(line)
            if apple and len({m[0] for m in mentions}) >= 3:
                lists += 1
                for platform, major, minor in mentions:
                    stated = (int(major), int(minor or 0))
                    if platform in apple and stated != apple[platform]:
                        want = f"{platform} {apple[platform][0]}" + (f".{apple[platform][1]}" if apple[platform][1] else "")
                        report.error("platforms", f"{label}:{number}: says {platform} {major}{'.' + minor if minor else ''}; Package.swift requires {want}")
                for platform in apple:
                    if platform not in {m[0] for m in mentions} and label.endswith("compatibility.md"):
                        report.error("platforms", f"{label}:{number}: the minimum platforms omit {platform}")
            if min_sdk:
                for stated in MIN_SDK_RE.findall(line):
                    if stated != min_sdk:
                        report.error("platforms", f"{label}:{number}: says minSdk {stated}; bunting-android requires {min_sdk}")
    compat = read(docs / "reference" / "compatibility.md")
    if apple and not any(len({m[0] for m in PLATFORM_MENTION_RE.findall(l)}) >= 3 for l in compat.splitlines()):
        report.error("platforms", "reference/compatibility.md doesn't list the Swift SDK's minimum platforms")
    if min_sdk and not MIN_SDK_RE.search(compat):
        report.error("platforms", f"reference/compatibility.md doesn't state minSdk {min_sdk}")
    report.ok("platforms", f"{lists} platform lists checked")


# --------------------------------------------------------------------------
# SDK symbols in snippets


TOKEN_RE = re.compile(r'"""[\s\S]*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*[\s\S]*?\*/')


def blank_strings_and_comments(code):
    """Replace string literals with "" and drop comments, so braces and
    parentheses in them don't confuse the bracket matching below."""
    return TOKEN_RE.sub(lambda m: '""' if m.group(0)[0] in "\"'" else " ", code)


def matching(code, start, open_char, close_char):
    """Index just past the bracket that closes the one at code[start]."""
    depth = 0
    for i in range(start, len(code)):
        if code[i] == open_char:
            depth += 1
        elif code[i] == close_char:
            depth -= 1
            if depth == 0:
                return i + 1
    return len(code)


def type_bodies(code, header):
    """Bodies of every type whose declaration matches `header` (a regex that
    ends just before the opening brace's line)."""
    code = blank_strings_and_comments(code)
    bodies = []
    for m in re.finditer(header, code):
        brace = code.find("{", m.end())
        if brace != -1:
            bodies.append(code[brace + 1: matching(code, brace, "{", "}") - 1])
    return bodies


def split_top_level(text):
    """Split on commas outside brackets, strings and closures."""
    parts, depth, current = [], 0, ""
    for ch in text:
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>" and depth:
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += ch
    if current.strip():
        parts.append(current)
    return [p.strip() for p in parts]


def depths(body):
    """Brace depth at each index of body."""
    out, depth = [], 0
    for ch in body:
        if ch == "}":
            depth -= 1
        out.append(depth)
        if ch == "{":
            depth += 1
    return out


def modifiers(body, index):
    """The declaration modifiers on the line before index."""
    return body[body.rfind("\n", 0, index) + 1: index]


def functions(body, keyword, public_only=None, top_level=True):
    """[(name, params_text)] for each `func`/`fun` declared at the top level
    of body. public_only: "swift" keeps public/open declarations, "kotlin"
    drops private/internal/protected ones."""
    found, level = [], depths(body)
    for m in re.finditer(rf"\b{keyword}\s+(?:<[^>]*>\s*)?(?:[\w.]+\.)?(\w+)\s*(?:<[^>()]*>\s*)?\(", body):
        if (top_level and level[m.start()] != 0) or not visible(modifiers(body, m.start()), public_only):
            continue
        open_paren = m.end() - 1
        found.append((m.group(1), body[open_paren + 1: matching(body, open_paren, "(", ")") - 1]))
    return found


def visible(mods, public_only):
    if public_only == "swift":
        return re.search(r"\b(public|open)\b", mods) is not None
    if public_only == "kotlin":
        return re.search(r"\b(private|internal|protected)\b", mods) is None
    return True


def properties(body, public_only):
    level = depths(body)
    return {
        m.group(1) for m in re.finditer(r"\b(?:var|let|val)\s+(\w+)", body)
        if level[m.start()] == 0 and visible(modifiers(body, m.start()), public_only)
    }


def swift_params(params_text):
    """[(external_label, has_default)] for a Swift parameter list."""
    params = []
    for param in split_top_level(params_text):
        head = param.split(":", 1)[0].split()
        if not head:
            continue
        params.append((head[0] if head else "_", "=" in param.split(":", 1)[-1]))
    return params


def swift_call_labels(args_text):
    labels = []
    for arg in split_top_level(args_text):
        m = re.match(r"^(\w+)\s*:(?!:)", arg)
        labels.append(m.group(1) if m else "_")
    return labels


def swift_labels_fit(params, labels, trailing_closure=False):
    """Whether a call's argument labels fit a declaration. Parameters with
    defaults may be omitted; the last parameter may instead be passed as a
    trailing closure, outside the parentheses, if the call has one."""
    i = 0
    for index, (label, has_default) in enumerate(params):
        if i < len(labels) and labels[i] == label:
            i += 1
        elif index == len(params) - 1 and trailing_closure:
            continue
        elif not has_default:
            return False
    return i == len(labels)


def call_arguments(code, open_paren):
    """(argument text, whether a trailing closure follows) for the call
    whose opening parenthesis is at code[open_paren]."""
    close = matching(code, open_paren, "(", ")")
    return code[open_paren + 1: close - 1], re.match(r"[ \t]*\{", code[close:]) is not None


def kotlin_param_names(params_text):
    names = set()
    for param in split_top_level(params_text):
        param = re.sub(r"^(?:@\w+(?:\.\w+)*(?:\([^)]*\))?\s*)+", "", param)  # annotations
        m = re.match(r"^(?:(?:vararg|noinline|crossinline|val|var|private|internal|protected|public|override|open)\s+)*(\w+)\s*:", param)
        if m:
            names.add(m.group(1))
    return names


def source_files(repo, roots, suffix):
    for root in roots:
        base = repo / root
        for path in sorted(base.rglob(f"*{suffix}")) if base.exists() else []:
            if "/test/" not in path.as_posix() and "/Tests/" not in path.as_posix():
                yield path


def swift_api(swift):
    """The Swift SDK's facade: Bunting's members and the events delegate."""
    members, props, delegate = {}, set(), {}
    for path in source_files(swift, ["Sources/Bunting"], ".swift"):
        text = read(path)
        for body in type_bodies(text, r"\b(?:class|actor|struct|extension)\s+Bunting\b[^{\n]*"):
            for name, params in functions(body, "func", "swift"):
                members.setdefault(name, []).append(swift_params(params))
            props.update(properties(body, "swift"))
        for body in type_bodies(text, r"\bprotocol\s+BuntingEventsDelegate\b[^{\n]*"):
            for name, params in functions(body, "func"):
                delegate[name] = [label for label, _ in swift_params(params)]
    return members, props, delegate


def kotlin_api(android):
    """The Android SDK's facade: Bunting, BuntingClient (with extension
    functions on either) and the events listener."""
    facade, client, listener = {}, {}, set()
    for path in source_files(android, ["."], ".kt"):
        text = blank_strings_and_comments(read(path))
        for target, pattern in ((facade, r"\bobject\s+Bunting\b[^{\n]*"), (client, r"\bclass\s+BuntingClient\b[^{\n]*")):
            for body in type_bodies(text, pattern):
                for name, params in functions(body, "fun", "kotlin"):
                    target.setdefault(name, []).append(kotlin_param_names(params))
                for name in properties(body, "kotlin"):
                    target.setdefault(name, []).append(None)
        for receiver, target in (("Bunting", facade), ("BuntingClient", client)):
            for m in re.finditer(rf"\bfun\s+(?:<[^>]*>\s*)?{receiver}\.(\w+)\s*\(", text):
                if not visible(modifiers(text, m.start()), "kotlin"):
                    continue
                open_paren = m.end() - 1
                params = text[open_paren + 1: matching(text, open_paren, "(", ")") - 1]
                target.setdefault(m.group(1), []).append(kotlin_param_names(params))
        for body in type_bodies(text, r"\binterface\s+BuntingEventsListener\b[^{\n]*"):
            listener.update(name for name, _ in functions(body, "fun"))
    return facade, client, listener


def named_type_bodies(code, header):
    """(name, body) for every declaration matching `header`, whose first
    group is the type's name."""
    code = blank_strings_and_comments(code)
    for m in re.finditer(header, code):
        brace = code.find("{", m.end())
        if brace != -1:
            yield m.group(1), code[brace + 1: matching(code, brace, "{", "}") - 1]


def initializers(body, public_only):
    """Parameter lists of the `init`s declared at the top level of a Swift
    type body (or `constructor`s of a Kotlin class body)."""
    found, level = [], depths(body)
    for m in re.finditer(r"\b(?:init\??|constructor)\s*(?:<[^>]*>\s*)?\(", body):
        if level[m.start()] != 0 or not visible(modifiers(body, m.start()), public_only):
            continue
        open_paren = m.end() - 1
        found.append(body[open_paren + 1: matching(body, open_paren, "(", ")") - 1])
    return found


SWIFT_TYPE_RE = r"\bpublic\s+(?:final\s+)?(class|struct|enum|actor|protocol)\s+(\w+)"


def swift_types(swift):
    """The Swift SDK's public types: name -> (kind, [init parameter lists]).
    A struct's memberwise initializer is internal, so only `public init`s
    count."""
    texts = [blank_strings_and_comments(read(p)) for p in source_files(swift, ["Sources"], ".swift")]
    types = {}
    for code in texts:
        for m in re.finditer(SWIFT_TYPE_RE, code):
            types.setdefault(m.group(2), (m.group(1), []))
    header = r"\b(?:(?:public\s+)?(?:final\s+)?(?:class|struct|enum|actor)|extension)\s+(\w+)\b[^{\n]*"
    for code in texts:
        for name, body in named_type_bodies(code, header):
            if name in types:
                types[name][1].extend(swift_params(params) for params in initializers(body, "swift"))
    return types


KOTLIN_CLASS_RE = re.compile(r"\b(?:(?:data|abstract|open|sealed|value)\s+)*class\s+(\w+)\s*(?:<[^>]*>\s*)?(?:(?:public\s+|internal\s+|private\s+)?constructor\s*)?(\()?")


def kotlin_types(android):
    """The Android SDK's public classes and top-level functions named like
    types (Compose screens): name -> [parameter-name sets]."""
    types = {}
    for path in source_files(android, ["."], ".kt"):
        if "/build/" in path.as_posix():
            continue
        code = blank_strings_and_comments(read(path))
        level = depths(code)
        for m in KOTLIN_CLASS_RE.finditer(code):
            if not visible(modifiers(code, m.start()), "kotlin"):
                continue
            overloads = types.setdefault(m.group(1), [])
            if m.group(2):
                open_paren = m.end() - 1
                overloads.append(kotlin_param_names(code[open_paren + 1: matching(code, open_paren, "(", ")") - 1]))
            else:
                overloads.append(set())  # the default constructor
        for name, body in named_type_bodies(code, r"\bclass\s+(\w+)\b[^{]*?(?=\{)"):
            if name in types:
                types[name].extend(kotlin_param_names(params) for params in initializers(body, "kotlin"))
        for name, params in functions(code, "fun", "kotlin"):
            if name[:1].isupper():
                types.setdefault(name, []).append(kotlin_param_names(params))
    return types


TYPE_CALL_RE = re.compile(r"(?<![.\w])@?([A-Z]\w*)\s*(?:<[^<>()\n]*>)?\s*\(")


def declared_in_snippet(code, name):
    return re.search(rf"\b(?:class|struct|enum|actor|protocol|typealias|object|interface|fun|func)\s+{name}\b", code) is not None


def check_swift_types(label, code, types, report):
    count = 0
    for m in TYPE_CALL_RE.finditer(code):
        name = m.group(1)
        if declared_in_snippet(code, name):
            continue
        if name not in types:
            if name.startswith("Bunting"):
                count += 1
                report.error("symbols", f"{label}: Swift snippet uses {name}(...), which the Swift SDK doesn't declare publicly")
            continue
        kind, inits = types[name]
        if kind in {"enum", "protocol"}:
            continue
        count += 1
        args, trailing = call_arguments(code, m.end() - 1)
        labels = swift_call_labels(args)
        if not inits:
            report.error("symbols", f"{label}: Swift snippet creates {name}(...), which has no public initializer")
        elif not any(swift_labels_fit(params, labels, trailing) for params in inits):
            shown = ", ".join(f"{l}:" for l in labels if l != "_") or "no labels"
            report.error("symbols", f"{label}: Swift snippet creates {name}({shown}), which matches no public initializer's argument labels")
    return count


def check_kotlin_types(label, code, types, report):
    count = 0
    for m in TYPE_CALL_RE.finditer(code):
        name = m.group(1)
        if declared_in_snippet(code, name):
            continue
        if name not in types:
            if name.startswith("Bunting"):
                count += 1
                report.error("symbols", f"{label}: Kotlin snippet uses {name}(...), which the Android SDK doesn't declare publicly")
            continue
        count += 1
        open_paren = m.end() - 1
        args = split_top_level(code[open_paren + 1: matching(code, open_paren, "(", ")") - 1])
        named = {a.group(1) for a in (re.match(r"^(\w+)\s*=(?!=)", arg) for arg in args) if a}
        if named and not any(named <= params for params in types[name]):
            unknown = named - set().union(*types[name]) or named
            report.error("symbols", f"{label}: Kotlin snippet passes {', '.join(sorted(unknown))} to {name}(...), which has no such parameter")
    return count


SWIFT_CALL_RE = re.compile(r"\b(?:Bunting(?:\.shared)?|bunting)\.(\w+)\s*\(")
# A property read that isn't followed by a call or a further member: a
# generated namespace (Bunting.shared.store.flag) is followed by a dot.
SWIFT_PROPERTY_RE = re.compile(r"\b(?:Bunting(?:\.shared)?|bunting)\.(\w+)\b(?!\s*[.(])")
KOTLIN_PROPERTY_RE = re.compile(r"\b(Bunting\.instance|Bunting|client)\.(\w+)\b(?!\s*[.(])")
KOTLIN_CALL_RE = re.compile(r"\b(Bunting\.instance|Bunting|client)\.(\w+)\s*\(")


def check_swift_snippet(label, body, api, report):
    members, props, delegate, types = api
    code = blank_strings_and_comments(body)
    count = check_swift_types(label, code, types, report)
    for m in SWIFT_CALL_RE.finditer(code):
        name = m.group(1)
        if name in props:
            continue  # a call on a property's value, such as Bunting.shared.store
        count += 1
        if name not in members:
            report.error("symbols", f"{label}: Swift snippet calls Bunting.{name}(...), which the Swift SDK doesn't declare")
            continue
        args, trailing = call_arguments(code, m.end() - 1)
        labels = swift_call_labels(args)
        if not any(swift_labels_fit(params, labels, trailing) for params in members[name]):
            shown = ", ".join(f"{l}:" for l in labels if l != "_") or "no labels"
            report.error("symbols", f"{label}: Swift snippet calls Bunting.{name}({shown}), which matches no declaration's argument labels")
    for m in SWIFT_PROPERTY_RE.finditer(code):
        name = m.group(1)
        if name == "shared" or name[:1].isupper() or is_generated_accessor(name, body):
            continue  # the singleton, a nested type, or a generated flag accessor
        count += 1
        if name not in props and name not in members:
            report.error("symbols", f"{label}: Swift snippet reads Bunting.{name}, which isn't a public property of Bunting")
    if "BuntingEventsDelegate" in code:
        for name, params in functions(code, "func", top_level=False):
            if not re.match(r"did|will", name):
                continue
            count += 1
            labels = [l for l, _ in swift_params(params)]
            if name not in delegate:
                report.error("symbols", f"{label}: {name} is not a BuntingEventsDelegate method")
            elif labels != delegate[name]:
                report.error("symbols", f"{label}: {name}({', '.join(labels)}) doesn't match BuntingEventsDelegate's {name}({', '.join(delegate[name])}), so it would never be called")
    return count


def check_kotlin_snippet(label, body, api, report):
    facade, client, listener, types = api
    code = blank_strings_and_comments(body)
    count = check_kotlin_types(label, code, types, report)
    for m in KOTLIN_CALL_RE.finditer(code):
        receiver, name = m.group(1), m.group(2)
        members = facade if receiver == "Bunting" else client
        count += 1
        if name not in members:
            report.error("symbols", f"{label}: Kotlin snippet calls {receiver}.{name}(...), which the Android SDK doesn't declare")
            continue
        open_paren = m.end() - 1
        named = {a.group(1) for a in (re.match(r"^(\w+)\s*=(?!=)", arg) for arg in split_top_level(code[open_paren + 1: matching(code, open_paren, "(", ")") - 1])) if a}
        overloads = [p for p in members[name] if p is not None]
        if named and overloads and not any(named <= params for params in overloads):
            report.error("symbols", f"{label}: Kotlin snippet passes {', '.join(sorted(named))} to {receiver}.{name}, which has no such parameter")
    for m in KOTLIN_PROPERTY_RE.finditer(code):
        receiver, name = m.group(1), m.group(2)
        if name[:1].isupper() or is_generated_accessor(name, body):
            continue
        members = facade if receiver == "Bunting" else client
        count += 1
        if name not in members:
            report.error("symbols", f"{label}: Kotlin snippet reads {receiver}.{name}, which the Android SDK doesn't declare")
    if "BuntingEventsListener" in code:
        for name in re.findall(r"\boverride\s+fun\s+(\w+)", code):
            count += 1
            if name not in listener:
                report.error("symbols", f"{label}: {name} is not a BuntingEventsListener method")
    return count


def gradle_extensions(android):
    """Gradle extensions the Android plugins register: name -> properties."""
    texts = {path: read(path) for path in source_files(android, ["."], ".kt") if "/build/" not in path.as_posix()}
    props = {}
    for text in texts.values():
        for name, body in named_type_bodies(text, r"\bclass\s+(\w+)\b[^{]*?(?=\{)"):
            props.setdefault(name, set()).update(properties(body, "kotlin"))
    return {
        m.group(1): props.get(m.group(2), set())
        for text in texts.values()
        for m in re.finditer(r'extensions\.create\(\s*"(\w+)"\s*,\s*(\w+)::class', text)
    }


def check_gradle_dsl(label, text, extensions, report):
    """Properties set in a `buntingCodegen { }` block, and the Property table
    on the same page, match the extension's properties."""
    count, used = 0, set()
    for lang, body in code_blocks(text):
        if lang not in {"kotlin", "kt", "groovy", "gradle"}:
            continue
        code = blank_strings_and_comments(body)
        for name, props in extensions.items():
            for m in re.finditer(rf"\b{name}\s*\{{", code):
                used.add(name)
                block = code[m.end(): matching(code, m.end() - 1, "{", "}") - 1]
                level = depths(block)
                for a in re.finditer(r"^\s*(\w+)\s*(?:=|\.set\s*\()", block, re.M):
                    if level[a.start(1)] != 0:
                        continue
                    count += 1
                    if a.group(1) not in props:
                        report.error("symbols", f"{label}: {name} {{ {a.group(1)} }} isn't a property of the {name} extension ({', '.join(sorted(props))})")
    table = set(table_rows(text, "Property"))
    for name in used:
        props = extensions[name]
        if table and table != props:
            problems = []
            if props - table:
                problems.append(f"lacks {', '.join(sorted(props - table))}")
            if table - props:
                problems.append(f"lists {', '.join(sorted(table - props))}, which the extension doesn't have")
            report.error("symbols", f"{label}: the {name} property table " + "; ".join(problems))
    return count


def table_rows(text, first_header):
    """First-column values (backticks stripped) of tables whose first header
    cell is first_header."""
    rows, in_table = [], False
    for line in text.splitlines() + [""]:
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else None
        if cells is None:
            in_table = False
        elif not in_table and cells[0] == first_header:
            in_table = True
        elif in_table and not set("".join(cells)) <= set("-: "):
            rows.append(cells[0].strip("` "))
    return rows


INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")


def kotlin_state_fields(android):
    """Properties of the BuntingState data class."""
    for path in source_files(android, ["bunting/src/main"], ".kt"):
        code = blank_strings_and_comments(read(path))
        m = re.search(r"\bdata\s+class\s+BuntingState\s*\(", code)
        if m:
            open_paren = m.end() - 1
            return kotlin_param_names(code[open_paren + 1: matching(code, open_paren, "(", ")") - 1])
    return None


def check_prose_api(label, text, swift, kotlin, state_fields, report):
    """Facade properties named in prose: `Bunting.shared.x` and
    `Bunting.instance.x` in inline code, the Swift status-properties table,
    and the list of BuntingState fields."""
    prose = re.sub(r"```[\s\S]*?```", "", text)
    count = 0
    for span in INLINE_CODE_RE.findall(prose):
        if swift:
            members, props = swift[0], swift[1]
            for m in re.finditer(r"\bBunting\.shared\.(\w+)\b(?!\s*\.)", span):
                if is_generated_accessor(m.group(1), text):
                    continue
                count += 1
                if m.group(1) not in props and m.group(1) not in members:
                    report.error("symbols", f"{label}: `{span}` names Bunting.shared.{m.group(1)}, which isn't public on the Swift Bunting")
        if kotlin:
            client = kotlin[1]
            for m in re.finditer(r"\bBunting\.instance\.(\w+)\b(?!\s*\.)", span):
                if is_generated_accessor(m.group(1), text):
                    continue
                count += 1
                if m.group(1) not in client:
                    report.error("symbols", f"{label}: `{span}` names Bunting.instance.{m.group(1)}, which BuntingClient doesn't declare")
    if swift and "/swift/" in label:
        props = swift[1]
        for name in table_rows(text, "Property"):
            if re.fullmatch(r"[a-z]\w*", name) and table_has_type_column(text):
                count += 1
                if name not in props:
                    report.error("symbols", f"{label}: the status properties table lists {name}, which isn't a public property of Bunting")
    if state_fields is not None:
        for line in prose.splitlines():
            if "`BuntingState` carries" in line:
                sentence = re.split(r"\.\s", line.split("`BuntingState` carries", 1)[1], maxsplit=1)[0]
                listed = {t for t in INLINE_CODE_RE.findall(sentence) if re.fullmatch(r"[a-z]\w*", t)}
                count += 1
                if listed != state_fields:
                    problems = []
                    if state_fields - listed:
                        problems.append(f"leaves out {', '.join(sorted(state_fields - listed))}")
                    if listed - state_fields:
                        problems.append(f"lists {', '.join(sorted(listed - state_fields))}, which it doesn't have")
                    report.error("symbols", f"{label}: the list of BuntingState fields " + "; ".join(problems))
    return count


def is_generated_accessor(name, text):
    """Whether name is the camelCase accessor of a flag key the page shows
    (max_retries -> maxRetries): codegen output, not the SDK's API."""
    snake = re.sub(r"(?<!^)([A-Z])", r"_\1", name).lower()
    return snake != name and re.search(rf"\b{re.escape(snake)}\b", text) is not None


def table_has_type_column(text):
    return re.search(r"^\|\s*Property\s*\|\s*Type\s*\|", text, re.M) is not None


def check_symbols(repos, docs, report):
    """SDK calls, argument labels, initializers and event callbacks in the
    docs' snippets match the SDKs' public types."""
    sources = site_pages(docs)
    for name in ("swift", "android"):
        if name in repos:
            sources += repo_markdown(name, repos[name])
    swift = (*swift_api(repos["swift"]), swift_types(repos["swift"])) if "swift" in repos else None
    kotlin = (*kotlin_api(repos["android"]), kotlin_types(repos["android"])) if "android" in repos else None
    extensions = gradle_extensions(repos["android"]) if "android" in repos else {}
    state_fields = kotlin_state_fields(repos["android"]) if "android" in repos else None
    calls = 0
    for path, label in sources:
        text = read(path)
        calls += check_gradle_dsl(label, text, extensions, report)
        calls += check_prose_api(label, text, swift, kotlin, state_fields, report)
        for lang, body in code_blocks(text):
            if lang == "swift" and swift:
                calls += check_swift_snippet(label, body, swift, report)
            if lang in {"kotlin", "kt"} and kotlin:
                calls += check_kotlin_snippet(label, body, kotlin, report)
    report.ok("symbols", f"{calls} SDK calls and callbacks in snippets checked")


BOOTSTRAP_KEY_RE = re.compile(r'(?:case\s+\w+\s*=\s*|@SerialName\(\s*)"([a-z_]+)"')
BOOTSTRAP_SOURCES = {
    "swift": ("Sources/Bunting/Storage/BootstrapConfig.swift", "developers/swift/installation.md"),
    "android": ("bunting/src/main/kotlin/com/bunting/storage/BootstrapConfig.kt", "developers/android/installation.md"),
}


def check_bootstrap_keys(repos, docs, report):
    """The bootstrap table on each installation page lists exactly the keys
    the SDK decodes."""
    for name, (source, page) in BOOTSTRAP_SOURCES.items():
        if name not in repos:
            continue
        in_code = set(BOOTSTRAP_KEY_RE.findall(read(repos[name] / source)))
        if not in_code:
            report.error("bootstrap", f"no bootstrap keys found in {GITHUB_REPOS[name]}/{source}; update BOOTSTRAP_SOURCES")
            continue
        rows, table = [], None
        for line in read(docs / page).splitlines() + [""]:
            if line.startswith("|"):
                table = (table or []) + [line]
                continue
            if table and any("`endpoint_url`" in row.split("|")[1] for row in table if row.count("|") > 2):
                rows = table
                break
            table = None
        documented = set()
        for row in rows:
            m = re.match(r"^\|\s*`([a-z_]+(?:\.[a-z_]+)*)`", row)
            if m:
                documented.update(m.group(1).split("."))
        for key in sorted(in_code - documented):
            report.error("bootstrap", f"docs/{page}: the bootstrap table doesn't list `{key}`, which {GITHUB_REPOS[name]}/{source} decodes")
        for key in sorted(documented - in_code):
            report.error("bootstrap", f"docs/{page}: the bootstrap table lists `{key}`, which {GITHUB_REPOS[name]}/{source} doesn't decode")
    report.ok("bootstrap", "bootstrap tables checked")


# --------------------------------------------------------------------------
# Links and text


MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
SITE_URL_RE = re.compile(re.escape(rules.SITE_BASE) + r"[^\s)\"'<>\]`,]*")
GITHUB_URL_RE = re.compile(r"https://github\.com/BenjaminBriggs/(Bunting-[A-Za-z]+)/(blob|tree)/main/([^\s)\"'<>\]`#?,]+)")
OUT_OF_REPO_RE = re.compile(r"(?:\.\./)+[\w.-]+(?:/[\w.#-]+)*")


def check_github_links(repos, docs_root, report):
    """Links to files in the repositories (blob/tree on main) must resolve."""
    checkouts = {GITHUB_REPOS[k]: v for k, v in repos.items()}
    checkouts["Bunting-Documentation"] = docs_root
    sources = [(p, p.relative_to(docs_root).as_posix()) for p in tracked_files(docs_root) if p.suffix in {".md", ".yml"}]
    for name, repo in repos.items():
        sources += [(p, f"{GITHUB_REPOS[name]}/{p.relative_to(repo).as_posix()}") for p in tracked_files(repo) if p.suffix in TEXT_SUFFIXES - {".json"}]
    count = 0
    for path, label in sources:
        for repo_name, _kind, target in GITHUB_URL_RE.findall(read(path)):
            if repo_name not in checkouts:
                continue  # that repository isn't checked out in this run
            count += 1
            target = target.rstrip(".;:")
            if not (checkouts[repo_name] / target).exists():
                report.error("github-links", f"{label}: links to {repo_name}/{target}, which doesn't exist on that branch")
    report.ok("github-links", f"{count} links into checked-out repositories")


def check_stale_text(label, text, report, is_markdown):
    if is_markdown:
        for pattern in rules.PLACEHOLDERS:
            if re.search(pattern, text, re.IGNORECASE):
                report.error("text", f"{label}: placeholder text matching {pattern}")
    for pattern, reason in rules.STALE_PHRASES:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            report.error("text", f"{label}: \"{m.group(0)}\" ({reason})")


def check_repo_links(name, repo, site, report):
    root = repo.resolve()
    count = 0
    for path in tracked_files(repo):
        if path.suffix not in TEXT_SUFFIXES:
            continue
        rel = path.relative_to(repo).as_posix()
        if "onformance/" in rel and path.suffix == ".json":
            continue
        text = read(path)
        label = f"{GITHUB_REPOS[name]}/{rel}"
        # Relative links that leave the repository, or point at nothing.
        if path.suffix == ".md":
            for target in MD_LINK_RE.findall(text):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE) or target.startswith("#"):
                    continue
                file_part = target.split("#")[0].split("?")[0]
                if not file_part:
                    continue
                resolved = (root / file_part.lstrip("/")) if file_part.startswith("/") else (path.parent.resolve() / file_part)
                resolved = Path(os.path.normpath(resolved))
                if root not in resolved.parents and resolved != root:
                    report.error("links", f"{label}: {target} leaves the repository; link to the docs site instead")
                elif not resolved.exists():
                    report.error("links", f"{label}: {target} does not exist")
        else:
            for target in OUT_OF_REPO_RE.findall(text):
                if "docs" not in target.split("/"):
                    continue
                resolved = Path(os.path.normpath(path.parent.resolve() / target.split("#")[0]))
                if root not in resolved.parents:
                    report.error("links", f"{label}: {target} points outside the repository; link to the docs site instead")
        # Links to the docs site.
        for url in SITE_URL_RE.findall(text):
            url = url.rstrip(".;:")
            count += 1
            rest = url[len(rules.SITE_BASE):]
            path_part, _, anchor = rest.partition("#")
            segments = [s for s in path_part.split("/") if s]
            if not segments:
                continue  # the site root redirects to the default version
            if not rules.SITE_VERSION_RE.match(segments[0]):
                report.error("links", f"{label}: {url} must include a version, e.g. {rules.SITE_BASE}latest/{path_part}")
                continue
            if segments[0] == "dev":
                report.error("links", f"{label}: {url} links the unreleased docs; use {rules.SITE_BASE}latest/{'/'.join(segments[1:])}")
                continue
            refs = site.refs_for(segments[0])
            if refs[0] is Site.MISSING:
                report.error("links", f"{label}: {url} names docs version {segments[0]}, which has no release tag")
                continue
            problems = []
            for ref in refs:
                where = f"the {segments[0]} docs ({ref})" if ref else "the docs"
                page = site.page_for("/".join(segments[1:]), ref)
                if page is None:
                    problems.append(f"{url} is not a page in {where}")
                elif anchor and anchor not in site.anchors(page, ref):
                    problems.append(f"{url} has no #{anchor} anchor on {page} in {where}")
                else:
                    problems = []
                    break
            if problems:
                report.error("links", f"{label}: " + "; ".join(problems))
        if rel != "CHANGELOG.md" and not TEST_PATH_RE.search(rel) and (path.suffix == ".md" or path.suffix in SOURCE_SUFFIXES):
            check_stale_text(label, text, report, is_markdown=path.suffix == ".md")
    report.ok("links", f"{GITHUB_REPOS[name]}: {count} links to the docs site")


# --------------------------------------------------------------------------


def problem_key(check, message):
    """A problem's identity across commits: line numbers move, the fact
    doesn't. admin-env messages also name the code file a variable was found
    in, which a refactor can move, so that file is left out. Everywhere else
    a path is what the problem is about (a link target, a rule's source), so
    it's kept."""
    message = re.sub(r":\d+(?=[:\s])", "", message)
    if check == "admin-env":
        message = re.sub(r"\bin [\w.-]+(?:/[\w.\[\]-]+)*\.(?:tsx?|[cm]?js|ya?ml)\b", "in <file>", message)
    return check, message


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--docs", required=True, type=Path, help="Bunting-Documentation checkout")
    parser.add_argument("--admin", type=Path)
    parser.add_argument("--swift", type=Path)
    parser.add_argument("--android", type=Path)
    parser.add_argument("--scope", choices=["admin", "swift", "android"], help="only check this repository against the docs")
    parser.add_argument("--site-dir", type=Path, help="built site, for exact anchor checks")
    parser.add_argument("--summary", type=Path, help="also write the report as Markdown to this file")
    parser.add_argument("--json", type=Path, help="also write the problems as JSON to this file")
    parser.add_argument("--baseline", type=Path, help="problems listed in this --json file (from the base branch) are reported but don't fail")
    args = parser.parse_args()

    docs_root = args.docs.resolve()
    docs = docs_root / "docs"
    repos = {k: getattr(args, k).resolve() for k in ("admin", "swift", "android") if getattr(args, k)}
    if args.scope:
        if args.scope not in repos:
            parser.error(f"--scope {args.scope} needs --{args.scope}")
        repos = {args.scope: repos[args.scope]}
    elif set(repos) != {"admin", "swift", "android"}:
        parser.error("a full run needs --admin, --swift and --android (or use --scope)")

    report = Report()
    site = Site(docs, args.site_dir)
    if "admin" in repos:
        check_admin_env(repos["admin"], docs, report)
        check_admin_api(repos["admin"], docs, report)
        check_admin_public(repos["admin"], docs, report)
        check_admin_env_defaults(repos["admin"], docs, report)
        check_admin_authz(repos["admin"], docs, report)
        check_admin_version(repos["admin"], docs, report)
    if "android" in repos:
        check_android(repos["android"], docs, report)
    if "swift" in repos:
        check_swift(repos["swift"], docs, report)
    check_defaults(repos, docs, report)
    check_code_strings(repos, docs, report)
    check_messages(repos, docs, report)
    check_platforms(repos, docs, report)
    check_symbols(repos, docs, report)
    check_bootstrap_keys(repos, docs, report)
    check_bundle(repos, docs, report, full=args.scope is None)
    check_github_links(repos, docs_root, report)
    for name, repo in repos.items():
        check_repo_links(name, repo, site, report)

    if args.json:
        args.json.write_text(json.dumps(report.problems, indent=1), encoding="utf-8")
    known = []
    if args.baseline and args.baseline.is_file():
        baseline = {problem_key(c, m) for c, m in json.loads(args.baseline.read_text(encoding="utf-8"))}
        known = [p for p in report.problems if problem_key(*p) in baseline]
        report.problems = [p for p in report.problems if problem_key(*p) not in baseline]

    for check, message in report.passed:
        print(f"ok    [{check}] {message}")
    for check, message in known:
        print(f"known [{check}] {message} (also fails on the base branch)")
    for check, message in report.problems:
        print(f"FAIL  [{check}] {message}")
    if args.summary:
        lines = ["## Docs fact check", ""]
        if report.problems:
            lines += [f"- **{c}**: {m}" for c, m in report.problems]
        else:
            lines.append("All checks passed." if not known else "No new problems.")
        if known:
            lines += ["", "Already failing on the base branch (not caused by this change):", ""]
            lines += [f"- **{c}**: {m}" for c, m in known]
        args.summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if report.problems:
        print(f"\n{len(report.problems)} problem(s). How to fix them: "
              f"{rules.SITE_BASE}latest/contributing/writing-docs/#automated-checks")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
