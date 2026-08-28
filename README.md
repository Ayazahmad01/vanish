# Vanish

**Live demo:** https://ccast2nqrvpjkelfccmvecgzsa0jdrqh.lambda-url.eu-north-1.on.aws/

**One-time, zero-knowledge secret links.** Paste a credential, get a link, send it. The
recipient opens it once and the ciphertext is deleted from AWS in the same operation that
returns it. The decryption key never reaches the server — it rides in the URL fragment,
which browsers do not transmit.

![Architecture](assets/architecture.png)

## Why

Sharing an API key or a database password over Slack or email leaves a permanent copy in
someone else's search index. Vanish makes the copy temporary by construction and makes the
server useless to an attacker: it holds ciphertext it has no key for, and it is not even
granted IAM permission to read that ciphertext without destroying it.

## Architecture

| Piece | What it does |
|---|---|
| **Lambda Function URL** | One `python3.12` / arm64 function serves both the HTML UI and the JSON API. No API Gateway, no CloudFront, no S3 bucket. |
| **DynamoDB** | Single table: `id` (partition key), `ciphertext`, `expiresAt`. TTL sweeps expired items for free. Provisioned 5 RCU / 5 WCU, inside the always-free allowance. |
| **IAM role** | Grants `PutItem` and `DeleteItem` only. `GetItem`, `Query` and `Scan` are not granted, so a non-destructive read is impossible. |
| **CloudFormation** | One template, one `deploy.sh`, one `destroy.sh`. Nothing is created by hand. |

### Three design decisions worth knowing

1. **The key travels in the fragment.** `…/s/<id>#<key>`. Everything after `#` stays in the
   browser, so AWS never sees a key even in access logs.
2. **Reads are atomic destroys.** `DeleteItem` with `ConditionExpression: attribute_exists(id)`
   and `ReturnValues: ALL_OLD` returns the payload and removes it in one call. Two concurrent
   readers cannot both win, and there is no read-then-delete window to crash in.
3. **Burning is `POST`, never `GET`.** Chat clients prefetch links to build previews. If the
   burn endpoint answered `GET`, Slack would consume secrets before the recipient clicked.

## Deploy

Requires AWS CLI v2 configured with credentials, plus `zip`.

```bash
git clone <your-repo-url> && cd vanish
./deploy.sh                        # ~2 minutes
# PROJECT=mysecrets AWS_REGION=eu-west-1 ./deploy.sh
```

The script deploys the CloudFormation stack, packages `src/` and publishes it with
`aws lambda update-function-code`, then prints the live URL. Re-run it any time — it is
idempotent and always reapplies the code after the stack update.

Tear everything down with:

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

## Cost

At demo volume this runs at $0. The Lambda free tier covers 1M requests and 400,000 GB-seconds
a month; DynamoDB's always-free allowance covers 25 GB and 25 RCU/WCU; TTL deletions are not
billed.

The `MaxConcurrency` parameter reserves concurrency as a blast-radius cap, but it defaults to
`0` (off). A brand-new AWS account has a total concurrency quota of 10, and Lambda rejects any
reservation that would leave fewer than 10 unreserved — so on a new account the deploy fails
with `UnreservedConcurrentExecution below its minimum value of [10]` unless this stays at 0.
Once your account quota is raised, set it to 5 or 10.

## Limits (honest ones)

- The endpoint is public and unauthenticated. Reserved concurrency is the only rate limit;
  put it behind CloudFront + WAF before real use.
- Anyone with the link is the recipient. That is the design — share the link over a channel
  the sender trusts.
- Whoever serves the JavaScript can change it. Zero-knowledge here means "the running server
  never receives a key", not "you never have to trust the deployer".
- Max payload 96 KB; max TTL 7 days.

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
