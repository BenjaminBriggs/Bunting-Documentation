"""Shared rules for the documentation checks.

Edit this file when the docs need a new rule: a phrase that was once true and
must not come back, a placeholder pattern, or an environment variable that a
library reads on Bunting's behalf. Each entry carries the reason, which is
printed when the rule fires.
"""

import re

SITE_BASE = "https://benjaminbriggs.github.io/Bunting-Documentation/"

# Versions served by the site (mike). Links from code repositories must name
# one of these as the first path segment, normally `latest`.
SITE_VERSION_RE = re.compile(r"^(latest|dev|\d+\.\d+)$")

# Claims that were false when they were removed. Matching is case-insensitive.
# The site lint skips code blocks and inline code; check_facts also runs these
# over the code repositories' Markdown and source files (doc comments feed DocC).
STALE_PHRASES = [
    (r"\bAND/OR\b", "Conditions within a variant are AND-only."),
    (r"\biCloud[- ]Keychain[- ](sync|backed)|(?<!not )\biCloud[- ](synced|backed)|in the device's iCloud Keychain",
     "The device ID is a device-only Keychain item; it is not synced through iCloud Keychain (BuntingIdentity.swift never sets kSecAttrSynchronizable)."),
    (r"\bsyncs? (via|through|with) iCloud", "The device ID is not synced through iCloud Keychain."),
    (r"(?<!not )(?<!n't )\biCloud[- ]sync(ed|ing)?\b", "The device ID is not synced through iCloud Keychain; Swift's identity differs from Android's only in surviving a reinstall."),
    (r"Apple platform apps", "Bunting supports Apple and Android apps."),
    (r"(<|&lt;|sub-)\s*\d*\s*(µs|microsecond)|<\s*\d+\s*ms\b", "No checked-in benchmark backs a latency figure."),
    (r"\bvisit /setup\b", "There is no /setup flow; the dashboard sends you to app creation."),
    (r"\bpreview (the )?bucketing\b", "The admin has no bucketing or evaluation preview."),
    (r"\block-free\b", "SDK flag reads take a lock (BuntingClient.kt synchronized(lock))."),
    (r"still decrypts? with `?SIGNING_KEY_SECRET",
     "With SIGNING_KEY_KMS_KEY_ID set, KMS is used for every key and local-scheme keys fail to decrypt (key-protection.ts)."),
    (r"API reference says it returns `?nil",
     "The Swift DocC for jsonData documents the {} return."),
    (r"\bexactly one `?didCompleteFetch",
     "Some fetches end without didCompleteFetch (a failed disk write; on Android, a network error fetching the .sig file)."),
]

# Placeholder text that must never ship in a link or snippet.
PLACEHOLDERS = [
    r"<your-org>",
    r"\byour-org\b",
    r"\byourusername\b",
    r"\bYOUR_ORG\b",
    r"github\.com/your[-_]?(name|user|org)",
]

# British spellings, to keep the site in American English: (pattern, suggestion).
BRITISH_SPELLINGS = [
    (r"\bbehaviours?\b", "behavior"),
    (r"\bcolours?\b", "color"),
    (r"\bfavours?\b", "favor"),
    (r"\binitialis(e|ed|es|ing|ation)\b", "initialize"),
    (r"\bserialis(e|ed|es|ing|ation)\b", "serialize"),
    (r"\bnormalis(e|ed|es|ing|ation)\b", "normalize"),
    (r"\borganis(e|ed|es|ing|ation)\b", "organize"),
    (r"\brecognis(e|ed|es|ing)\b", "recognize"),
    (r"\bauthoris(e|ed|es|ing|ation)\b", "authorize"),
    (r"\bartefacts?\b", "artifact"),
    (r"\bcancelled\b", "canceled"),
    (r"\blabell(ed|ing)\b", "labeled"),
    (r"\bmodell(ed|ing)\b", "modeled"),
]

# Markers of unfinished pages.
UNFINISHED = [
    (r"This page is being written", "Stub page."),
    (r"\bTODO\b", "Unresolved TODO."),
    (r"\bTBD\b", "Unresolved TBD."),
    (r"\bcoming soon\b", "Promise of unreleased work."),
]

# Environment variables that the admin documents but that are read by a
# library rather than by Bunting's own code, with the reason.
EXTERNAL_ENV = {
    "AUTH_MICROSOFT_ENTRA_ID_ISSUER": "read by the Auth.js Microsoft Entra ID provider",
}

# Runtime internals that operators don't set; never required in the docs.
INTERNAL_ENV = re.compile(r"^(NODE_ENV|NEXT_[A-Z0-9_]+)$")

# Defaults the docs state, checked against the code. Each entry:
#   label,
#   sources: [(repository, file, regex capturing the value, multiplier to the base unit)];
#     every source must agree,
#   keywords: a site line is a candidate when it matches any of these
#     (all_keywords: it must match every one),
#   values: [(regex capturing a stated value, multiplier to the base unit)].
# Every value stated on a candidate line must equal the code's value, and at
# least one line must state it, so rewording a sentence can't silently drop it.
CODE_DEFAULTS = [
    {
        "label": "default minimum fetch interval",
        "sources": [
            ("admin", "src/app/setup/app/page.tsx", r"minIntervalHours:\s*(\d+)", 3600),
            ("admin", "src/lib/bootstrap.ts", r"min_interval_seconds\s*\?\?\s*(\d+)", 1),
            ("admin", "src/app/api/bootstrap/plist/route.ts", r"min_interval_seconds\s*\?\?\s*(\d+)", 1),
        ],
        "keywords": [r"min_interval_seconds", r"minimum interval", r"check(?:s|ing)? for updates"],
        "values": [
            (r"min_interval_seconds(?:\W{0,4}|`?\s+(?:(?:defaults?\s+)?to|is|of)\s+|</key>\s*<integer>)(\d+)", 1),
            (r"(?<![\d.])(\d+)\s*seconds\b", 1),
            (r"(?<![\d.])(\d+)\s*hours?\b", 3600),
        ],
    },
    {
        "label": "default hard TTL",
        "sources": [
            ("admin", "src/app/setup/app/page.tsx", r"hardTtlDays:\s*(\d+)", 1),
            ("admin", "src/lib/bootstrap.ts", r"hard_ttl_days\s*\?\?\s*(\d+)", 1),
            ("admin", "src/app/api/bootstrap/plist/route.ts", r"hard_ttl_days\s*\?\?\s*(\d+)", 1),
        ],
        "keywords": [r"hard_ttl_days", r"\bhard TTL\b"],
        "values": [
            (r"hard_ttl_days(?:\W{0,4}|`?\s+(?:(?:defaults?\s+)?to|is|of)\s+|</key>\s*<integer>)(\d+)", 1),
            (r"(?<![\d.])(\d+)\s*days?\b", 1),
        ],
    },
    {
        "label": "publish rate limit per minute",
        "sources": [("admin", "src/middleware.ts", r"limit:\s*(\d+),\s*windowMs:\s*60_000", 1)],
        "keywords": [r"publish", r"per[- ]minute"],
        "all_keywords": True,
        "values": [(r"(?<![\d.])(\d+)\s+(?:requests?\s+)?per[- ]minute", 1)],
    },
]

# Literal strings the docs quote that are defined in code. Every mention on
# the site (matched by "mentions") must equal the code's value, and the code's
# sources must agree with each other.
CODE_STRINGS = [
    {
        "label": "signature response header",
        "sources": [
            ("swift", "Sources/BuntingVerify/PublicKeyInfo.swift", r'headerName\s*=\s*"([^"]+)"'),
            ("android", "bunting-verify/src/main/kotlin/com/bunting/verify/PublicKeyInfo.kt", r'HEADER_NAME\s*:\s*String\s*=\s*"([^"]+)"'),
        ],
        "mentions": r"\bx-[a-z0-9-]*signature\b",
        "ignore_case": True,  # HTTP header names are case-insensitive
    },
    # The names a new app depends on in its first hour: if code and docs
    # disagree, the quickstarts fail.
    {
        "label": "Swift bootstrap file name",
        "sources": [
            ("swift", "Sources/Bunting/Storage/BootstrapConfig.swift", r'forResource:\s*"(\w+)",\s*withExtension:\s*"plist"'),
            ("admin", "src/app/api/bootstrap/plist/route.ts", r'filename="(\w+)\.plist"'),
        ],
        "mentions": r"\b(\w+)\.plist\b",
        "except": {"Info"},
    },
    {
        "label": "seed config file name",
        "sources": [
            ("swift", "Sources/Bunting/Storage/ConfigStore.swift", r'forResource:\s*"(\w+)",\s*withExtension:\s*"json"'),
            ("swift", "Plugins/BuntingCodegenPlugin/plugin.swift", r'appending\(path:\s*"(\w+)\.json"\)'),
            ("android", "bunting-android/src/main/kotlin/com/bunting/android/BuntingAndroid.kt", r'seedAssetName:\s*String\?\s*=\s*"(\w+)\.json"'),
            ("android", "bunting-codegen-gradle/src/main/kotlin/com/bunting/codegen/BuntingCodegenPlugin.kt", r'seedConfig\.convention\([^)]*"src/main/assets/(\w+)\.json"'),
        ],
        "mentions": r"\b(Bunting[A-Z]\w*)\.json\b",
    },
    {
        "label": "Android bootstrap file name",
        "sources": [
            ("android", "bunting-android/src/main/kotlin/com/bunting/android/BuntingAndroid.kt", r'bootstrapAssetName:\s*String\s*=\s*"(\w+)\.json"'),
            ("android", "bunting-codegen-gradle/src/main/kotlin/com/bunting/codegen/BuntingCodegenPlugin.kt", r'bootstrapConfig\.convention\([^)]*"src/main/assets/(\w+)\.json"'),
            ("admin", "src/app/api/bootstrap/json/route.ts", r'filename="(\w+)\.json"'),
        ],
        "mentions": r"\b(bunting_\w+)\.json\b",
    },
    {
        "label": "Swift fetch-config plugin verb",
        "sources": [("swift", "Package.swift", r'verb:\s*"([\w-]+)"')],
        # Not anchors such as #fetch-and-cache-semantics.
        "mentions": r"(?<![#\w-])(fetch-[a-z]+)(?![\w-])",
        "required": True,
    },
    {
        "label": "Android fetch task name",
        "sources": [("android", "bunting-codegen-gradle/src/main/kotlin/com/bunting/codegen/BuntingCodegenPlugin.kt", r'tasks\.register\("(fetch\w+)"')],
        "mentions": r"\b(fetch[A-Z]\w*)\b",
        "except": {"fetchPolicy"},  # the admin's field name
        "required": True,
    },
    {
        "label": "Android codegen default package",
        "sources": [("android", "bunting-codegen-gradle/src/main/kotlin/com/bunting/codegen/BuntingCodegenPlugin.kt", r'packageName\.convention\("([\w.]+)"\)')],
        "mentions": r"\b(com\.bunting\.gen\w*)\b",
        "required": True,
    },
    {
        "label": "Swift SDK's log subsystem",
        "sources": [("swift", "Sources/Bunting/Support/Logging.swift", r'subsystem:\s*"([^"]+)"')],
        # A capture group, when present, is the part compared.
        "mentions": r"subsystem (?:`([\w.]+)`|==\s*\"([\w.]+)\")",
        "required": True,
    },
]

# Messages the docs quote (in backticks) that come from other software, so
# the messages check doesn't look for them in Bunting's code. Give the source.
EXTERNAL_MESSAGES = {
    "Failed to prepare server": "Next.js, when the instrumentation hook throws at boot",
    "An error occurred while loading instrumentation hook:": "Next.js",
    "P1001 Can't reach database server": "Prisma",
    "P1000 Authentication failed": "Prisma",
    "Unsupported state or unable to authenticate data": "Node.js crypto, when AES-GCM decryption fails",
    "Human-readable message": "placeholder in the Admin API's error envelope example",
}

# Heading case. H1s and nav titles are in Title Case; H2 to H4 are in sentence
# case. A capitalized word after the first in a sentence-case heading must be
# an acronym or CamelCase name (SDK, SwiftUI), contain a digit (S3), follow a
# colon, sit in code or quotes, or be one of these proper nouns.
PROPER_NOUNS = {
    "Actions", "Admin API", "Amazon", "American", "Android", "Apple", "Auth.js", "Bunting",
    "Caddy", "Central", "CloudFront", "Cloudflare", "Compose", "Docker", "Edge", "English",
    "Entra", "Fastly", "Gradle", "Google", "Helm", "Jest", "Keychain", "Kotlin", "Kubernetes",
    "Lambda", "Linux", "Mac", "Markdown", "Maven", "Microsoft", "Next.js", "Node", "Okta",
    "Pages", "Playwright", "Portal", "Postgres", "Prisma", "Railway", "Render", "Resend",
    "Swift", "Windows", "Xcode",
}

# Words that stay lowercase inside a Title Case heading (unless first or last).
TITLE_SMALL_WORDS = {
    "a", "an", "and", "as", "at", "but", "by", "for", "from", "in", "into", "nor", "of",
    "off", "on", "or", "per", "the", "to", "via", "vs", "with",
}
