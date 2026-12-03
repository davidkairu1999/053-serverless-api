# Project 053 — Serverless API

A stateless, AWS Lambda-compatible fictional catalog and quotation API. The handler
accepts API Gateway HTTP API payload version 2.0 and uses integer cents throughout.
The application has no third-party Python runtime dependencies and makes no network
calls. Cloud deployment is outside this laboratory's authorized scope.

**Current evidence:** 142 local tests passed on Python 3.12.2/macOS arm64, with
100% measured application statement and branch coverage. SAM 1.174.1 template lint
passed offline. Docker is unavailable on the development Mac; real Lambda RIE and
SAM HTTP execution remain pending the isolated Linux CI run. The workflow and
verification scripts are implemented, but their presence is not runtime evidence.
See [verification](docs/verification.md) for the exact distinction.

## API

| Route | Behavior |
| --- | --- |
| `GET /health` | Fixed service name, version and readiness response |
| `GET /items` | Three explicitly fictional USD catalog products |
| `POST /quote` | Validated item lines, integer-cent line totals and grand total |

Example quote body:

```json
{"items":[{"sku":"notebook","quantity":2},{"sku":"pencil","quantity":3}]}
```

The result is exactly **3195 cents**: `2 × 1299 + 3 × 199`. Catalog prices are
synthetic fixtures, not real products, cloud prices or financial advice. Quotes do
not create an order, charge a payment, persist data or promise stock availability.

Every handler response explicitly contains `statusCode`, JSON `body`, response
`headers` and `isBase64Encoded: false`. Success uses a `data` object; expected
client failures use a fixed `error` code/message without reflecting input bodies.
Validation rejects duplicate JSON keys/SKUs, unknown fields, missing fields,
noninteger quantities including booleans, unknown products and malformed events.
Decoded bodies are bounded to 4096 bytes before JSON parsing; quantity is 1–100.
At most 20 input lines are accepted structurally, though the three-item catalog and
duplicate-SKU rejection permit at most three valid distinct lines.

## Install and verify without Docker

Prerequisites: Python 3.12 and network access for ordinary dependency downloads.
All environments, caches, SAM state and synthetic temporary files stay in this
repository. The separate SAM environment keeps its tooling dependencies out of the
application runtime. Lockfiles pin transitive versions and SHA-256 package hashes.

```sh
python3.12 -m venv .venv
python3.12 -m venv .sam-venv
.venv/bin/python -m pip --cache-dir .cache/pip install --require-hashes -r requirements-dev.txt
.sam-venv/bin/python -m pip --cache-dir .cache/pip install --require-hashes -r requirements-sam.txt
mkdir -p evidence .scratch/tmp
.venv/bin/ruff check app scripts tests
.venv/bin/ruff format --check app scripts tests
.venv/bin/pytest --cov=app --cov-report=term-missing --cov-report=json:evidence/coverage.json --junitxml=evidence/unit-tests.xml
.venv/bin/python scripts/sam_tool.py validate
.venv/bin/python scripts/demo.py
```

The SAM wrapper exposes only local commands. It removes ambient AWS authentication,
points AWS/Boto files to empty owned files, disables metadata lookup and telemetry,
isolates SAM/Docker client state, and denies every Botocore resource API call before
transport. Validation specifically runs `sam validate --lint --region us-east-1`.
The region selects a schema partition; it does not provision anything. The
process-only guard is tested against an attempted SDK operation with no credentials.
Do not invoke SAM deployment commands for this laboratory.

## Start, invoke, verify and stop with Docker

Prerequisites: an existing local Docker engine and the locked tooling above. No
Docker installation, daemon/global configuration change, privileged container,
host socket mount or cloud credential is required. Choose an unused owned instance
name and port. The explicit context must resolve to a local Unix socket; remote
Docker endpoints are rejected. Native `arm64` and `amd64` engines are supported by
the harness; native runtime execution is established only by observed evidence.

```sh
export P100_PROJECT=p100-053-local-session
export P100_PORT=18053
export P100_DOCKER_CONTEXT=default
.venv/bin/python scripts/runtime.py start
curl --fail-with-body --max-time 15 -H 'Content-Type: application/json' \
  --data-binary @events/quote.json \
  http://127.0.0.1:18053/2015-03-31/functions/function/invocations
.venv/bin/python scripts/runtime.py stop

# Full runtime verification starts and removes its own containers and network.
.venv/bin/python scripts/verify_runtime.py | tee evidence/runtime-demo.txt
.venv/bin/python scripts/scan.py
.venv/bin/python scripts/runtime.py destroy
.venv/bin/python scripts/runtime.py resources
```

Use `set -o pipefail` when capturing the verification output in a shell pipeline.
`start` exposes the Lambda Runtime Interface Emulator's invocation endpoint, not
the API's `/quote` route directly. The full verifier first checks six actual RIE
invocations, removes that container, then starts `sam local start-api` and checks
four real HTTP requests including `/health`, `/items` and `/quote`. SAM's temporary
HTTP server also binds `127.0.0.1:18053`. No development endpoint is public.

The [AWS Python base image](https://docs.aws.amazon.com/lambda/latest/dg/python-image.html)
contains the runtime client and local emulator; its digest is pinned in the
Dockerfile. [SAM local start-api](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/using-sam-cli-local-start-api.html)
provides local HTTP event conversion. Neither tool establishes a real AWS deployment.

## Verification, safety and limitations

- `.github/workflows/verify.yml` runs installation, lint, tests, tooling audits,
  SAM validation, actual Docker/RIE/SAM execution, informational image/config scans
  and cleanup on an isolated Ubuntu runner with minimal `contents: read` permission.
- `evidence/runtime.json` records actual checks and teardown. PASS is assigned only
  after required runtime checks and cleanup succeed; cleanup failures still write
  failed evidence. Raw SAM logs remain private ignored scratch files. Public error
  evidence contains fixed diagnostic categories and a bounded log hash.
- Resources carry a unique `io.project100.instance` label. The harness checks that
  SAM's generated image and container preserve it, remain nonroot, use the owned
  network and publish only loopback ports. Teardown rechecks ownership before removal.
- `stop` removes only this instance's containers/network. `destroy` also removes
  positively labeled images, with derived images before their parent. No global prune.
  Base-image and dependency caches are not application resources and are retained.
- The RIE container uses UID/GID 10001, a read-only root filesystem, bounded memory/
  CPU/PIDs, dropped capabilities and an owned dedicated bridge network, with no host mounts.
  SAM controls its own emulation container options; its actual isolation is checked
  and reported separately rather than assumed equivalent to the RIE hardening.
- No authentication, persistence, idempotency key, authorizer, API custom domain,
  IAM deployment, cloud scalability or AWS billing behavior is implemented or claimed.
  Only used v2 envelope fields are validated; additional AWS context is ignored.
  Queries and GET bodies are intentionally unsupported. SAM may handle unmapped
  HTTP routes before the handler, so its gateway-level errors are outside the
  handler's explicit response contract.

Read [architecture](docs/architecture.md), [learning guide](docs/learning-guide.md),
[verification](docs/verification.md), [project report](docs/project-report.md) and
the [actual sanitized local transcript](docs/demo.txt).

**Reserved independent learner challenge:** add a local DynamoDB-compatible
persistence adapter tested with an isolated emulator. It remains unimplemented.
Documentation review, personal walkthrough and independent practice remain pending.
