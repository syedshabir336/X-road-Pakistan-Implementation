# Security policy

## Scope and deployment warning

This repository is an independent synthetic-data proof of concept. It is not an official government service and is not approved for real citizen, identity, education, business, civil-registration, or health data. Do not deploy the demo topology on a public or government network.

See [the production readiness gate](docs/production-readiness-gate.md) for the current release blockers. A green CI run is not a security certification or authorization to process official data.

## Reporting a vulnerability

Please do not disclose suspected vulnerabilities in public issues, discussions, pull requests, or social media.

Use GitHub's private vulnerability reporting feature for this repository if it is enabled. If private reporting is unavailable, contact the repository maintainer privately through a verified contact channel listed on the maintainer's GitHub profile and request an encrypted communication method before sending exploit details.

Include:
- affected component, version/commit, and deployment mode;
- impact and realistic attack prerequisites;
- minimal reproduction steps or a proof of concept that uses synthetic data only;
- any suggested mitigation.

Do not include real personal data, credentials, tokens, private keys, or production system details in a report.

## Response expectations

This is a best-effort community project and has no guaranteed security response SLA or staffed security team. A report will be triaged when maintainers are available. Do not assume a report is being actively investigated until acknowledged. Coordinated disclosure timing should be agreed privately with the reporter.

## Supported versions

Only the current default branch is expected to receive security fixes. No release branch or production deployment is currently supported.
