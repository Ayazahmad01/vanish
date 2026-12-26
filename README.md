<div align="center">
  <img src="docs/project-cover.svg" alt="Vanish project cover" width="100%">
</div>

# Vanish

**One-time encrypted secret links · AWS serverless · Browser-side cryptography**

[Architecture](#architecture) · [Local development](#develop-and-test-locally) · [Verification](#verification) · [Limitations](#limits-honest-ones)

**Project demo (existing link):** https://ccast2nqrvpjkelfccmvecgzsa0jdrqh.lambda-url.eu-north-1.on.aws/

Vanish is a privacy-oriented serverless prototype for sharing a secret through an encrypted, single-use link.
The recipient reveals the secret once; the ciphertext is removed from DynamoDB by the same operation that
returns it. In the implemented flow, the decryption key remains in the browser's URL fragment, which is not
sent to the server in the HTTP request. Use fictional sample text in the public demo, not real credentials.

![Architecture](assets/architecture.png)

## Why

Sharing an API key or a database password over Slack or email leaves a permanent copy in
someone else's search index. Vanish demonstrates an alternative: the application stores ciphertext,
and its Lambda role is not granted permission to read a stored item through a non-destructive database
operation. This reduces the amount of plaintext handled by the backend, but does not remove the need to trust the browser code,
link delivery channel, deployment and infrastructure.

## Product walkthrough

| Create a link | Reveal a link |
| :--- | :--- |
| ![Vanish create-link interface](assets/screenshot-create.png) | ![Vanish reveal-link interface](assets/screenshot-reveal.png) |
| Enter sample text and select a lifetime. | Open the resulting URL and explicitly reveal the secret. |

## Architecture

| Piece | What it does |
|---|---|
| **Lambda Function URL** | One `python3.12` / arm64 function serves both the HTML UI and the JSON API. No API Gateway, no CloudFront, no S3 bucket. |
| **DynamoDB** | Single table: `id` (partition key), `ciphertext`, `expiresAt`. TTL sweeps expired items. Provisioned 5 RCU / 5 WCU. |
| **IAM role** | Grants `PutItem` and `DeleteItem` only. `GetItem`, `Query` and `Scan` are not granted, so this role cannot use those non-destructive read operations. |
| **CloudFormation** | One template, one `deploy.sh`, one `destroy.sh`. Nothing is created by hand. |

### Three design decisions worth knowing

1. **The key travels in the fragment.** `…/s/<id>#<key>`. Everything after `#` stays in the
   browser in the intended flow; it is not transmitted in the HTTP URL.
2. **Reads are atomic destroys.** `DeleteItem` with `ConditionExpression: attribute_exists(id)`
   and `ReturnValues: ALL_OLD` returns the payload and removes it in one call. Two concurrent
   readers cannot both win, and there is no read-then-delete window to crash in.
3. **Burning is `POST`, never `GET`.** Chat clients prefetch links to build previews. If the
   burn endpoint answered `GET`, Slack would consume secrets before the recipient clicked.

## Deploy

The following commands provision or remove real AWS resources. Run only in a deliberately configured AWS account with an understood budget.
Requires AWS CLI v2 configured with credentials, plus `zip`.

```bash
git clone https://github.com/Ayazahmad01/vanish.git
cd vanish
./deploy.sh                        # ~2 minutes
# PROJECT=mysecrets AWS_REGION=eu-west-1 ./deploy.sh
```

The script deploys the CloudFormation stack, packages `src/` and publishes it with
`aws lambda update-function-code`, then prints the live URL. The script is intended to be idempotent
and reapplies the code after the stack update.

To remove the project resources only when you intend to do so, run:

```bash
./destroy.sh
```

## Develop and test locally

```bash
python3 local_server.py                 # http://127.0.0.1:8000, in-memory table
python3 -m unittest discover -s tests    # 15 handler tests
python3 tests/test_e2e.py                # 19 checks in real Chromium (needs playwright)
```

`local_server.py` stubs boto3 and calls the exact Lambda handler with Function URL-shaped
events, so routing, status codes and headers are exercised for real without an AWS account.

The end-to-end test drives the actual UI in Chromium and asserts what matters: the stored
blob contains no plaintext and no key, the second open returns 404, a wrong key fails to
decrypt, and a link visited without its fragment warns instead of burning.

## Verification

The repository includes a local in-memory DynamoDB stand-in, 15 handler test methods and a Chromium end-to-end script.
These checks cover routing, atomic consumption, expiration, payload validation and browser decryption. The existing
project documentation describes 19 end-to-end checks. These counts describe the included checks and prior documentation,
not a new test run for this README update.

## Cost

The template is sized for low-volume demonstration use: provisioned DynamoDB at 5 RCU / 5 WCU,
one Lambda function and a Function URL. Actual charges depend on the AWS account, region, current pricing,
free-tier eligibility and usage. Check the applicable AWS pricing and billing dashboard before deploying;
a $0 total bill is not guaranteed.

The `MaxConcurrency` template parameter defaults to `0` (no reservation). If Lambda rejects a reservation
with `UnreservedConcurrentExecution below its minimum value of [10]`, review the account's current concurrency
quota and leave the parameter at its documented default until the desired reservation is supported. Concurrency
settings alone do not cap total AWS charges.

## Limits (honest ones)

- This is a technical demonstration, not an independently audited or production-certified secret-management service.
- The endpoint is public and unauthenticated. The repository does not implement application-level rate limiting;
  review access controls, abuse prevention and cost controls before real use.
- Anyone with the link is the recipient. That is the design — share the link over a channel
  the sender trusts.
- Whoever serves the JavaScript can change it. Zero-knowledge here means "the running server
  never receives a key", not "you never have to trust the deployer".
- The server accepts up to 96 KB of ciphertext and up to seven days of TTL by default.

## Layout

```
infra/template.yaml   CloudFormation: table, role, function, function URL
src/index.py          Lambda handler (routing, create, atomic burn)
src/index.html        Single-file UI with WebCrypto AES-256-GCM
local_server.py       Dev server with an in-memory DynamoDB stand-in
tests/                Unit tests + Chromium end-to-end test
deploy.sh destroy.sh  One command each
```

MIT licensed.
