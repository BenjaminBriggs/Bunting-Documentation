#!/usr/bin/env bash
# Deploy one version of the site to the gh-pages branch with mike.
#
#   scripts/deploy_version.sh dev        # from main: the unreleased docs
#   scripts/deploy_version.sh v1.0       # from a release tag (v1.0 or v1.0.2): version 1.0
#
# A release becomes `latest` (and the site's default) unless a newer release is
# already deployed, so fixing an old release's docs never hides the current one.
# Until the first release, `dev` carries the `latest` alias so /latest/ links work.
# Commits to the local gh-pages branch; the caller pushes it.
set -euo pipefail

target="${1:?usage: deploy_version.sh dev|vX.Y[.Z]}"

newest_release() {
  mike list --json | python3 -c '
import json, sys
versions = [v["version"] for v in json.load(sys.stdin)]
releases = sorted((tuple(int(p) for p in v.split(".")), v) for v in versions if v.replace(".", "").isdigit())
print(releases[-1][1] if releases else "")
'
}

newer_or_equal() {  # $1 >= $2, both X.Y
  python3 -c 'import sys; a, b = (tuple(int(p) for p in v.split(".")) for v in sys.argv[1:]); sys.exit(0 if a >= b else 1)' "$1" "$2"
}

if [[ "$target" == "dev" ]]; then
  if [[ -z "$(newest_release)" ]]; then
    mike deploy --update-aliases --title "dev (unreleased)" dev latest
    mike set-default latest
  else
    mike deploy --title "dev (unreleased)" dev
  fi
elif [[ "$target" =~ ^v([0-9]+)\.([0-9]+)(\.[0-9]+)?$ ]]; then
  version="${BASH_REMATCH[1]}.${BASH_REMATCH[2]}"
  newest="$(newest_release)"
  if [[ -z "$newest" ]] || newer_or_equal "$version" "$newest"; then
    mike deploy --update-aliases "$version" latest
    mike set-default latest
  else
    mike deploy "$version"
  fi
else
  echo "Unknown target '$target': expected dev or a tag like v1.0 or v1.0.2" >&2
  exit 1
fi

# Unversioned paths (links from before the site was versioned) land on the
# matching page of the latest release.
tmp="$(mktemp -d)"
git worktree add --quiet "$tmp" gh-pages
cp "$(dirname "$0")/../versioning/404.html" "$tmp/404.html"
if [[ -n "$(git -C "$tmp" status --porcelain)" ]]; then
  git -C "$tmp" add 404.html
  git -C "$tmp" commit --quiet -m "Update root 404 redirect"
fi
git worktree remove --force "$tmp"

mike list
