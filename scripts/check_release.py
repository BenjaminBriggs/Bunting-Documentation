#!/usr/bin/env python3
"""Check that a docs release tag only publishes versions people can download.

Usage:
  check_release.py --docs DOCS --tag vX.Y[.Z]

DOCS is this repository's root, as for check_facts.py.

Pushing a vX.Y or vX.Y.Z tag publishes /X.Y/ and points /latest/ at it (see
deploy.yml). Before that happens, the release's row in the Compatibility
matrix (docs/reference/compatibility.md) must exist, and every component
version in it must be released:

- Admin X.Y.Z: tag vX.Y.Z in Bunting-Admin, and the image
  ghcr.io/benjaminbriggs/bunting-admin:X.Y.Z.
- Swift SDK X.Y.Z: tag X.Y.Z in Bunting-Swift (Swift Package Manager resolves
  versions from tags).
- Android SDK X.Y.Z: tag vX.Y.Z in Bunting-Android, the bunting and
  bunting-android libraries on Maven Central, and the codegen plugin on the
  Gradle Plugin Portal.

The order of operations is on docs/contributing/releasing.md. Exits 1 and
lists what is missing if anything is.
"""

import argparse
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_facts import column, compat_matrix  # noqa: E402

GITHUB = "https://github.com/BenjaminBriggs"
IMAGE = "benjaminbriggs/bunting-admin"
MAVEN = "https://repo1.maven.org/maven2/io/github/benjaminbriggs"
PLUGIN_ID = "io.github.benjaminbriggs.bunting.codegen"
PLUGIN_PORTAL = "https://plugins.gradle.org/m2/" + PLUGIN_ID.replace(".", "/")
MARKER = f"{PLUGIN_ID}.gradle.plugin"


def release_of(tag):
    """'v1.0' or 'v1.0.1' -> '1.0'; None if the tag isn't a release tag."""
    m = re.fullmatch(r"v(\d+)\.(\d+)(?:\.\d+)?", tag)
    return f"{m.group(1)}.{m.group(2)}" if m else None


def tag_exists(repo, tag):
    result = subprocess.run(
        ["git", "ls-remote", "--exit-code", "--tags", f"{GITHUB}/{repo}.git", f"refs/tags/{tag}"],
        capture_output=True, text=True,
    )
    return result.returncode == 0


def url_exists(url, headers=None):
    request = urllib.request.Request(url, method="HEAD", headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return 200 <= response.status < 300
    except urllib.error.HTTPError:
        return False


def image_exists(version):
    """Whether the public GHCR image has this tag (anonymous pull token)."""
    try:
        with urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{IMAGE}:pull", timeout=30) as response:
            token = json.load(response)["token"]
    except (urllib.error.URLError, KeyError, ValueError):
        return False
    accept = ", ".join([
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    ])
    return url_exists(f"https://ghcr.io/v2/{IMAGE}/manifests/{version}",
                      {"Authorization": f"Bearer {token}", "Accept": accept})


def requirements(row):
    """(description, kind, *args) for everything the matrix row promises."""
    out = []
    for version in column([row], "Admin"):
        out.append((f"Bunting-Admin tag v{version}", "tag", "Bunting-Admin", f"v{version}"))
        out.append((f"image ghcr.io/{IMAGE}:{version}", "image", version))
    for version in column([row], "Swift"):
        out.append((f"Bunting-Swift tag {version}", "tag", "Bunting-Swift", version))
    for version in column([row], "Android"):
        out.append((f"Bunting-Android tag v{version}", "tag", "Bunting-Android", f"v{version}"))
        for artifact in ("bunting", "bunting-android"):
            out.append((f"io.github.benjaminbriggs:{artifact}:{version} on Maven Central", "url",
                        f"{MAVEN}/{artifact}/{version}/{artifact}-{version}.pom"))
        out.append((f"plugin {PLUGIN_ID} {version} on the Gradle Plugin Portal", "url",
                    f"{PLUGIN_PORTAL}/{MARKER}/{version}/{MARKER}-{version}.pom"))
    return out


def check(docs, tag, checks=None):
    """Problems (strings) for publishing tag; empty when it can go out."""
    checks = checks or {"tag": tag_exists, "image": image_exists, "url": url_exists}
    release = release_of(tag)
    if release is None:
        return [f"{tag} isn't a docs release tag (vX.Y or vX.Y.Z)"]
    _, rows = compat_matrix(Path(docs) / "docs")
    row = next((r for r in rows if r.get("Product release", "").strip("` ") == release), None)
    if row is None:
        return [f"reference/compatibility.md has no release matrix row for {release}"]
    problems = []
    for description, kind, *args in requirements(row):
        if not checks[kind](*args):
            problems.append(f"{description} doesn't exist yet")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--docs", type=Path, required=True, help="the docs repository root")
    parser.add_argument("--tag", required=True, help="the docs tag being published, e.g. v1.0")
    args = parser.parse_args()
    problems = check(args.docs, args.tag)
    for problem in problems:
        print(f"::error::{problem}")
    if problems:
        print(f"Not publishing {args.tag}: release every component in its matrix row first "
              "(docs/contributing/releasing.md, step 3), then re-run this workflow.")
        return 1
    print(f"{args.tag}: every component version in the release's matrix row is released.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
