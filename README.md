# Bunting Documentation

Documentation site for [Bunting](https://github.com/BenjaminBriggs/Bunting-Admin), a self-hosted feature flag and rollout system for Apple and Android platforms.

Published at <https://benjaminbriggs.github.io/Bunting-Documentation/> via GitHub Pages.

## Local development

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/mkdocs serve        # http://127.0.0.1:8000
.venv/bin/mkdocs build --strict
```

## Deployment

Pushes to `main` trigger `.github/workflows/deploy.yml`, which builds with `mkdocs build --strict` and deploys to GitHub Pages. The repository's Pages source must be set to **GitHub Actions**.

## Related repositories

- [Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin) — web admin for authoring, signing, and publishing flag configs
- [Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift) — Swift SDK for Apple platforms
- [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android) — Kotlin SDK for Android
