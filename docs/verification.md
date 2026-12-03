# Verification record

Recorded local date: **2026-12-03**. Platform: macOS arm64, Python 3.12.2.
This record distinguishes executed checks from planned CI runtime verification.

| Check | Observed result |
| --- | --- |
| Hash-locked development tooling installation | PASS |
| Hash-locked isolated SAM 1.174.1 tooling installation | PASS |
| Ruff source lint and formatting | PASS |
| Pytest | 153 passed, zero skips |
| Application statement coverage | 142/142, 100% |
| Application branch coverage | 68/68, 100% |
| Development tooling audit | 35 packages, zero known vulnerabilities |
| SAM tooling audit | 83 packages, zero known vulnerabilities |
| pip dependency consistency | Both tool environments passed |
| SAM template lint | PASS with empty AWS config and AWS SDK resource-call denial |
| Actual synthetic handler demonstration | PASS; `docs/demo.txt` contains captured output |
| Docker image build / Lambda RIE execution | PENDING isolated Linux CI; no local Docker executable |
| SAM local HTTP routing | PENDING isolated Linux CI |
| Container image/configuration scan | PENDING Linux scanner/runtime environment |
| Runtime resource cleanup | PENDING actual infrastructure creation and teardown |
| Published final SHA / matching Actions run | PENDING publication verification |

Tests cover strict v2 event fields, path/method consistency, header validation,
raw and base64 byte bounds, UTF-8 failures, malformed/deep JSON, duplicate keys,
strict document shape, catalog allowlisting, quantity limits, duplicate SKUs and
exact integer arithmetic. Additional tests verify removal of ambient AWS auth,
empty owned config, actual process-local AWS API denial, runtime-name/context/port
validation and evidence preservation under injected teardown failures. Coverage
measures `app/` only; 100% executed application coverage is not proof of all behavior
or runtime correctness. Tooling/harness coverage is not claimed.

The application itself uses only the Python standard library. Tool audit results
describe the locked development and SAM dependencies at the recorded date; they do
not describe the container's OS/runtime packages. The pinned Trivy script performs
bounded, informational image and Dockerfile checks on supported Linux amd64. It
reports scanner/network/database unavailability explicitly and never converts that
state into zero findings. SAM schema validation is separate from Dockerfile scanning.

The full Docker verifier requires six actual RIE invocation cases and four SAM HTTP
cases, checks ownership/nonroot/loopback properties, stops RIE before SAM starts,
and writes `evidence/runtime.json` even if cleanup fails. A final workflow step
removes positively owned images and records empty resource lists. Raw SAM logs and
AWS config files are excluded from Git/artifact uploads. Sanitized failure evidence
uses fixed diagnostic categories and a bounded log digest.

Local follow-up: the exact SAM 1.174.1 generator was inspected after the first
real CI attempt passed all six RIE cases but exited before SAM HTTP readiness.
Its root-assuming RAPID image build is incompatible with an inherited nonroot
image. The guarded build-only adapter is tested for final runtime UID, preserved
upstream instructions, and rejection of unexpected image prefixes, layers, and
instruction shapes. The actual pinned SAM subprocess confirms both this adapter
and the unchanged AWS API denial are active. SAM template lint and all 153 tests
pass locally. These checks do not establish that the next container/SAM runtime
attempt succeeds; a new exact-commit CI run remains mandatory.

Reproduce exact commands from the README. CI uses an isolated Ubuntu 24.04 runner
and native x86_64 containers; the Mac's handler and template checks must not be
described as container execution. No actual AWS deployment or cloud expenditure is
authorized or verified. The release checkpoint must supply the eventual exact SHA
and matching successful CI URL before this project can be classified Implemented.
