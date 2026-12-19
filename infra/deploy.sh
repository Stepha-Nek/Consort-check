#!/usr/bin/env bash
# Build the image, push it to ECR and deploy the CloudFormation stacks.
#
#   infra/deploy.sh
#
# Needs: AWS CLI v2 with credentials, Docker. Optional environment variables:
#   STACK_NAME       base stack name            (default: consort-check)
#   AWS_REGION       region                     (default: the CLI's configured region)
#   CERTIFICATE_ARN  ACM certificate for HTTPS  (default: none, HTTP only)
#   SEED             1 to add the demo data     (default: 0)
set -euo pipefail

cd "$(dirname "$0")/.."

STACK_NAME=${STACK_NAME:-consort-check}
export AWS_REGION=${AWS_REGION:-$(aws configure get region || true)}
: "${AWS_REGION:?Set AWS_REGION or configure a default region}"

echo "==> Image repository stack ($STACK_NAME-ecr, $AWS_REGION)"
aws cloudformation deploy \
  --stack-name "$STACK_NAME-ecr" \
  --template-file infra/ecr.yaml \
  --no-fail-on-empty-changeset

REPO_URI=$(aws cloudformation describe-stacks --stack-name "$STACK_NAME-ecr" \
  --query "Stacks[0].Outputs[?OutputKey=='RepositoryUri'].OutputValue" --output text)

# Tags are immutable: commit hash, plus a timestamp if the tree has local changes.
TAG=$(git rev-parse --short HEAD)
git diff --quiet HEAD || TAG="$TAG-dirty-$(date +%Y%m%d%H%M%S)"
IMAGE="$REPO_URI:$TAG"

if aws ecr describe-images --repository-name "${REPO_URI#*/}" --image-ids imageTag="$TAG" >/dev/null 2>&1; then
  echo "==> Image $IMAGE already pushed"
else
  echo "==> Building and pushing $IMAGE"
  aws ecr get-login-password | docker login --username AWS --password-stdin "${REPO_URI%%/*}"
  docker build --platform linux/amd64 -t "$IMAGE" .
  docker push "$IMAGE"
fi

echo "==> App stack ($STACK_NAME) - the first run takes ~15 minutes (RDS)"
aws cloudformation deploy \
  --stack-name "$STACK_NAME" \
  --template-file infra/app.yaml \
  --capabilities CAPABILITY_IAM \
  --no-fail-on-empty-changeset \
  --parameter-overrides \
    ImageUri="$IMAGE" \
    CertificateArn="${CERTIFICATE_ARN:-}" \
    Seed="${SEED:-0}"

URL=$(aws cloudformation describe-stacks --stack-name "$STACK_NAME" \
  --query "Stacks[0].Outputs[?OutputKey=='Url'].OutputValue" --output text)
echo "==> Deployed: $URL"
