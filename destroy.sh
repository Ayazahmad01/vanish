#!/usr/bin/env bash
# Remove every resource Vanish created. Nothing is left behind to bill you for.
set -euo pipefail
STACK="${STACK:-${PROJECT:-vanish}}"
REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-us-east-1}}"

echo "==> Deleting stack '$STACK' in $REGION"
aws cloudformation delete-stack --region "$REGION" --stack-name "$STACK"
aws cloudformation wait stack-delete-complete --region "$REGION" --stack-name "$STACK"
echo "Done. Table, function, URL, role and log group are gone."
