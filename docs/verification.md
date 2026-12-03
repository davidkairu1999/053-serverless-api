# Verification record

The verified source snapshot is [`d6447d007def83ed08fc4605ecbb51797e0e8b0f`](https://github.com/davidkairu1999/053-serverless-api/commit/d6447d007def83ed08fc4605ecbb51797e0e8b0f), exercised by [successful Linux run 47228229039](https://github.com/davidkairu1999/053-serverless-api/actions/runs/47228229039). This document records observed evidence rather than predicting a later run. The batch release checkpoint separately records the final documentation commit and its matching successful workflow.

| Check | Observed result |
| --- | --- |
| Unit and safety tests | 154 passed; no failures, errors or skips |
| Application statement and branch coverage | 142/142 statements and 68/68 branches, 100%; harness excluded |
| Ruff lint and formatting | Passed |
| Hash-locked development/SAM installations and pip consistency | Passed |
| Development dependency audit | 35 distributions; zero known vulnerabilities |
| SAM 1.174.1 dependency audit | 83 distributions; zero known vulnerabilities |
| SAM template validation | Passed with isolated empty AWS configuration and SDK resource-call denial |
| Actual Lambda RIE | Six requests passed: health, catalog, exact quote, invalid quantity, oversized body, malformed event |
| Actual SAM local HTTP | Four requests passed: health, catalog, quote, invalid quantity |
| Runtime boundaries | Nonroot UID 10001, unprivileged, owned labels and loopback bindings verified |
| Trivy 0.77.0 Dockerfile configuration scan | Completed; zero findings |
| Trivy application image scan | Completed across OS and language inventories; zero known findings at scan time |
| Final cleanup | Owned containers, networks and images all absent |

The sanitized [machine-readable evidence](observed-evidence.json) and [actual terminal demonstration](demo.txt) retain the source/run identity. Local Python 3.12.2/macOS checks also passed 154 tests and full measured application coverage. The authoring Mac has no Docker; all container claims above come from the isolated Linux runner.

## Security update and runtime decisions

The first image scan identified fixable rpm, SQLite and unused pip findings. Exact patched RPM versions are now installed from the explicitly pinned Amazon Linux repository release `2023.12.20261112`, and unused pip is removed. A build attempt that omitted the repository release could not resolve the newer exact packages. Pinning the release made the build and full emulation pass. AWS documents this release for both the [rpm advisory](https://alas.aws.amazon.com/AL2023/ALAS2023-2026-3430.html) and [SQLite advisory](https://alas.aws.amazon.com/AL2023/ALAS2023-2026-3452.html). A TCP liveness healthcheck resolves the earlier missing-healthcheck configuration finding.

SAM's pinned generated-image builder assumes root during RAPID image construction. A process-local adapter verifies the SAM version, generator source hash, complete instruction sequence and owned image before switching only the build instructions to root and restoring UID 10001. Tests reject unexpected generators and instructions. Actual SAM execution remained nonroot. The emulator and denial of AWS SDK resource operations are unchanged.

## Limits

These checks establish local runtime emulation, not deployment to AWS, production reliability, or absence of all vulnerabilities. The scan covers the application image and Dockerfile; it does not scan the disposable SAM-derived image or a production cloud account. The API is stateless and uses fictional catalog data. The independent DynamoDB-compatible persistence challenge remains unimplemented. Documentation review, personal walkthrough and independent practice remain pending.
