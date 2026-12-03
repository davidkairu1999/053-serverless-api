# Architecture and decisions

```text
Unit/direct demonstration -> app.handler.lambda_handler

Local invocation:
127.0.0.1:18053 -> pinned Lambda RIE -> runtime client -> handler

Local HTTP verification, after RIE removal:
127.0.0.1:18053 -> SAM HTTP gateway -> owned Lambda emulation container -> handler

Handler: v2 envelope -> bounded byte decoding -> route/method gate
         -> strict quote JSON validation -> integer-cent arithmetic -> proxy response
```

`app/handler.py` is deliberately small and stateless. `parse_event` validates the
used HTTP API v2 fields, normalizes unique header names and bounds body decoding.
`quote` rejects duplicate JSON keys and unexpected document/item fields before
consulting the fixed catalog. Integer quantities and unit prices produce integer
line/grand totals without floating-point rounding. The response builder centralizes
JSON serialization, no-store caching and non-base64 proxy contracts.

The three product names/prices are fictional application fixtures. No database,
payment system, AWS SDK import or external request exists in the handler. Catalog
responses are serialized afresh, so clients cannot mutate server catalog state.
The normal Lambda runtime context argument is accepted but not used.

The template uses `AWS::Serverless::HttpApi`, three HTTP API v2 event bindings and
an image-based function. Its image parameter is restricted to the owned local
tag pattern. Architecture defaults to arm64; the harness supplies the native
engine architecture, including x86_64 on Linux CI. The Lambda base image's immutable
digest pins the runtime distribution. There is no SAM deployment workflow or AWS
credential configuration.

`scripts/sam_tool.py` isolates the version-pinned SAM CLI. The pinned version's
`__SAM_CLI_APP_DIR` test hook redirects its metadata into `.scratch/sam-config`;
this version-specific integration is a deliberate maintenance obligation. Empty
owned AWS config/credential files and Docker client config prevent inherited
authentication/proxy configuration from reaching SAM's local containers. A
process-only `sitecustomize` hook replaces Botocore's resource API dispatcher with
a denial before transport. `sam validate --lint` consumes schemas locally. An
unexpected need for an AWS resource API fails rather than contacting it.

SAM 1.174.1 generates a RAPID image Dockerfile with `ADD` followed by `mv/chmod`.
Those build steps assume root and conflict with the application's explicit UID
10001. A narrowly scoped process-local compatibility adapter checks the exact
SAM version, SHA-256 of the generator source, owned image prefix, empty layers,
architecture, and complete generated Dockerfile shape. It inserts root only for
SAM's unchanged build instructions, then restores `USER 10001:10001` as the final
instruction. Installed SAM files and the actual RAPID executable are unchanged;
runtime ownership checks remain mandatory. Unexpected versions, source, images,
layers, or instruction shapes are rejected. This pinned integration requires
review when SAM changes and is not represented as unmodified upstream behavior.

SAM's layer cache is explicitly under `.scratch/sam-layers`, file watching is
disabled for the bounded verification, and debug logs remain private scratch.
Published diagnostics contain only fixed classifications, allowlisted exception
types, and SAM module/line locations, never raw log lines or environment values.

`scripts/runtime.py` uses an explicit Docker context only after checking that its
endpoint is a local Unix socket. All managed resources carry the exact instance
label; public ports use loopback. Creation refuses an already running owned stack.
Teardown checks labels before deleting resources and never invokes global pruning.
`verify_runtime.py` runs RIE and SAM sequentially, verifies inherited labels on
SAM-generated images/containers, and preserves evidence even if shutdown fails.
It checks local responses; it does not claim AWS service parity, cloud IAM
correctness, production security or concurrency capacity.

Client errors distinguish malformed events/JSON (400), unknown handler routes
(404), unsupported methods (405), decoded-body overflow (413), media type (415)
and semantic item validation (422). A recognized method on an unknown route returns
404. Method mismatch on a recognized route carries an `allow` header. Error messages
are fixed and never include request bodies, headers or AWS context values.

The local tooling assumes a single operator controls the owned repository and
instance namespace. Symlink checks prevent ordinary accidental redirection; hostile
concurrent filesystem or Docker-daemon manipulation is outside the threat model.
Application input cannot select paths, templates, commands or runtime resource names.

Delivery artifacts are source and a locally built OCI image. No registry push or
AWS deployment is part of this project. Reserved persistence remains absent.
