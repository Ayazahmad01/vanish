#!/usr/bin/env bash
# Deploy Vanish to your AWS account. Requires: awscli v2, zip, an AWS profile
# with permission to create Lambda/DynamoDB/IAM/CloudFormation resources.
#
#   ./deploy.sh                  # deploy stack "vanish" to your default region
#   PROJECT=myname ./deploy.sh   # different resource prefix
#   AWS_REGION=eu-west-1 ./deploy.sh
set -euo pipefail

PROJECT="${PROJECT:-vanish}"
STACK="${STACK:-$PROJECT}"
REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

command -v aws >/dev/null || { echo "aws CLI not found. Install AWS CLI v2 first."; exit 1; }
command -v zip >/dev/null || { echo "zip not found. Install zip first."; exit 1; }

echo "==> Deploying stack '$STACK' to $REGION"
aws cloudformation deploy \
  --region "$REGION" \
  --stack-name "$STACK" \
  --template-file "$ROOT/infra/template.yaml" \
  --parameter-overrides "ProjectName=$PROJECT" \
  --capabilities CAPABILITY_IAM \
  --no-fail-on-empty-changeset

FUNCTION=$(aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='FunctionName'].OutputValue" --output text)
APP_URL=$(aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='AppUrl'].OutputValue" --output text)

echo "==> Packaging application code"
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
cp "$ROOT/src/index.py" "$ROOT/src/index.html" "$BUILD/"
( cd "$BUILD" && zip -q -r app.zip index.py index.html )

echo "==> Publishing code to $FUNCTION"
aws lambda update-function-code \
  --region "$REGION" \
  --function-name "$FUNCTION" \
  --zip-file "fileb://$BUILD/app.zip" \
  --publish >/dev/null

aws lambda wait function-updated --region "$REGION" --function-name "$FUNCTION"

echo
echo "Vanish is live:"
echo "  $APP_URL"
echo
echo "Smoke test:"
echo "  curl -s ${APP_URL}healthz"
