# Contributing

Bunting is built in four repositories. Contributions to any of them are welcome: bug reports, fixes, docs, tests and features.

| Repository | What it holds | Contributor guide |
|---|---|---|
| [Bunting-Admin](https://github.com/BenjaminBriggs/Bunting-Admin) | The web admin, the reference decoder and the conformance vectors | [CONTRIBUTING.md](https://github.com/BenjaminBriggs/Bunting-Admin/blob/main/CONTRIBUTING.md) |
| [Bunting-Swift](https://github.com/BenjaminBriggs/Bunting-Swift) | The Swift SDK, its SwiftPM plugins and `bunting-cli` | [CONTRIBUTING.md](https://github.com/BenjaminBriggs/Bunting-Swift/blob/main/CONTRIBUTING.md) |
| [Bunting-Android](https://github.com/BenjaminBriggs/Bunting-Android) | The Android SDK, its Gradle plugin and `bunting-cli` | [CONTRIBUTING.md](https://github.com/BenjaminBriggs/Bunting-Android/blob/main/CONTRIBUTING.md) |
| [Bunting-Documentation](https://github.com/BenjaminBriggs/Bunting-Documentation) | This site: every product doc | [Writing Docs](writing-docs.md) |

## Where to start

- [Codebase Overview](codebase-overview.md): how the repositories are laid out and how they connect.
- [Writing Docs](writing-docs.md): where documentation lives, which page to update for a change, and the checks every pull request runs.
- [Changing the Wire Contract](changing-the-contract.md): the process for any change to the config artifact, which touches all three code repositories.
- [Releasing Bunting](releasing.md): the order of operations for a product release across the four repositories.

## Every change that users can notice is documented

A pull request that changes behavior someone using or running Bunting can notice comes with a docs pull request in Bunting-Documentation, linked from its description. The **Docs gate** check in each code repository enforces this, and checks the docs' facts (configuration variables, API routes, versions, links) against the code. See [The docs workflow](writing-docs.md#the-docs-workflow).

## Reporting security issues

Report vulnerabilities privately, through the **Security** tab (**Report a vulnerability**) of the affected repository, rather than in a public issue.
