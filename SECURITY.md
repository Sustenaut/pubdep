# Security

## Reporting a vulnerability

<!-- pubrules:begin report -->

Report it privately through GitHub: [report a vulnerability](https://github.com/Sustenaut/pubdep/security/advisories/new) (the repository's Security tab, "Report a vulnerability"). Please don't open a public issue for it.

Say which version is affected, how to reproduce it, and what an attacker could do.

<!-- pubrules:end report -->

## Supported versions

<!-- pubrules:begin versions -->

Releases are cut only from `main`, with pubrel. A fix is released as the next version of `pubdep`. Earlier versions get no separate fixes.

<!-- pubrules:end versions -->

## What pubdep protects against

`pubdep external` and `pubdep source` read packages that strangers published, and a
package may have been written to attack what reads it. Nothing in the archive is run
or written to disk. An archive is refused when a path leads out of its folder, when
it is too large or has too many files, or when its installer could read it
differently. A link in a tar archive is refused too. A file that couldn't be read is
named in the report.

A clean report doesn't say that a release is safe. Code can hide what it uses in
ways pubdep doesn't see, such as a macro given a path in pieces or a property read
by a name that is worked out. Someone who can push to the project's own repository
can pass every check, and a publisher's proof is read without checking its
signature. The parsers are compiled code, so read archives in a job that holds no
secrets.

## What is checked

<!-- pubrules:begin checks -->

| CI checks | Pull request | Merge queue | Push to `main` |
|---|---|---|---|
| The tests pass (`make rules`), and the files pubrules manages are current | yes | yes | yes |
| The Python advisories for the locked dependencies | yes | yes | yes |
| OSV-Scanner: known vulnerabilities in the locked dependencies | yes | yes | yes |
| GitHub's review of the dependencies a change adds | yes | yes | no |
| SonarQube Cloud's scan, which on `main` only reports | yes | no | yes |

CI may skip a check that already passed on the same files. CI may also skip checks for a change to only `audit/`, `docs/`, the changelog, change notes and a release's records and version lines, where no code names what changed.

`ci.yml` has these jobs too:

- `release`, on a pull request, runs `pubrel check`, which holds that a change to the code records what it changes and that a release is signed and has the version its changes require. On a push to `main` it tags the version that was released, which it has the right to do.

The other workflows:

- `proofs.yml` runs on a pull request, in the merge queue, on a push to `main` and when a person starts it.
- `third-party.yml` runs on a pull request.
- `wheel.yml` runs when a release is published and when a person starts it.

<!-- pubrules:end checks -->

## How a release is made

<!-- pubrules:begin releases -->

`pubrel prepare` makes a release's signed record and a pull request that carries it. The release is tagged once that is merged into `main`.

The release's record is signed with a key release.json lists for `schryer`. release.json names no security check to run as the release is cut. CI audits the locked dependencies before that, on every pull request. The record states: built files.

`wheel.yml` builds the wheel from the release's tag and attaches it to the release on GitHub. It uploads the same file to PyPI by trusted publishing, so no PyPI token is stored.

What each release's record holds is in [CHANGELOG.md](https://github.com/Sustenaut/pubdep/blob/main/CHANGELOG.md).

<!-- pubrules:end releases -->
