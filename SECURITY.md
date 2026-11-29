# Security policy

OpenCylinder is a lock. Security problems matter more here than almost
anywhere else, and we want to hear about them — including uncomfortable ones.

> [!CAUTION]
> OpenCylinder is in **early development and not production-secure** (see the
> README's [Security status](README.md#security-status) and the
> [threat model](docs/threat-model.md)). Known open weaknesses are listed
> there; you don't need to report those, but ideas to fix them are welcome.

## Reporting a vulnerability

**Please do not open a public issue for a vulnerability.**

Use GitHub's private vulnerability reporting: on the repository page,
**Security → Report a vulnerability**. Only the maintainers see the report.

Helpful to include: the component (card format, lock firmware,
libopencylinder, manager, tools), the version or commit, what an attacker
needs (a card? physical access? network access to the manager?), and what they
gain (opening a door, reading or changing cards, keys, personal data, denial of
service).

## What happens then

| Step | Target |
|---|---|
| Acknowledgement | within 7 days |
| First assessment (valid? how severe? who is affected?) | within 14 days |
| Fix or documented mitigation | within 90 days, sooner for critical issues |
| Public advisory (GitHub Security Advisory, CHANGELOG) | when the fix is available, coordinated with you |

You will be credited in the advisory unless you prefer not to be.

## Supported versions

During early development only the latest state of `main` and the latest tag of
each component (`fw-*`, `manager-*`, `tools-*`, `hw-*`) receive fixes. Once a
component reaches 1.0, a support period will be stated here.

## Scope

In scope: everything in this repository — card format and specs, lock
firmware, `libopencylinder`, the manager (web application, encoder agent, CLI),
tools and scripts, hardware designs.

Out of scope: third-party components (report those upstream, e.g. the
Proxmark3 client, mbedTLS, Python packages — the [SBOM](docs/sbom.md) lists
them), attacks that need the site's own keys or an administrator's account,
and physical attacks on the bench hardware (it is a development setup).

## If you built something on OpenCylinder

If you run or ship something based on OpenCylinder code and need to know about
vulnerabilities before publication, contact the maintainers through the same
private channel; we will include you in coordinated disclosure.
