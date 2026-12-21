#!/usr/bin/env bash
# Deploy CONSORT Check to one EC2 instance (app + Postgres + Caddy) with CloudFormation.
#
#   AWS_REGION=eu-west-1 infra/ec2/deploy.sh
#   DOMAIN=consort.example.org ACME_EMAIL=me@example.org infra/ec2/deploy.sh
#
# First run: creates the ECR stack, pushes the image, creates the app stack (~5 min).
# Later runs: push a new image and update the stack; cfn-hup on the instance rolls
# it out within a minute or two. Needs: AWS CLI with credentials, Docker.
set -euo pipefail

cd "$(dirname "$0")"
NAME=${STACK_NAME:-consort-check-ec2}
REGION=${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region || true)}}
[ -n "$REGION" ] || { echo "Set AWS_REGION" >&2; exit 1; }
export AWS_DEFAULT_REGION=$REGION
# CFN_ROLE_ARN: optional CloudFormation service role (CI passes the one from github-oidc.yaml).
ROLE=()
[ -n "${CFN_ROLE_ARN:-}" ] && ROLE=(--role-arn "$CFN_ROLE_ARN")
cfn() { aws cloudformation "$@"; }

echo "==> Account: $(aws sts get-caller-identity --query Arn --output text), region $REGION"

echo "==> ECR stack ($NAME-ecr)"
cfn deploy "${ROLE[@]}" --stack-name "$NAME-ecr" --template-file ecr.yaml \
  --parameter-overrides "RepositoryName=$NAME" --no-fail-on-empty-changeset
REPO=$(cfn describe-stacks --stack-name "$NAME-ecr" \
  --query "Stacks[0].Outputs[?OutputKey=='RepositoryUri'].OutputValue" --output text)

# Tags are immutable: commit hash, plus a timestamp if the tree has local changes.
TAG=$(git rev-parse --short HEAD)
git diff --quiet HEAD -- ../.. || TAG="$TAG-dirty-$(date +%Y%m%d%H%M%S)"

if aws ecr describe-images --repository-name "$NAME" --image-ids imageTag="$TAG" >/dev/null 2>&1; then
  echo "==> Image $REPO:$TAG already pushed"
else
  echo "==> Building and pushing $REPO:$TAG"
  aws ecr get-login-password | docker login --username AWS --password-stdin "${REPO%%/*}"
  docker build --platform linux/amd64 -t "$REPO:$TAG" ../..
  docker push "$REPO:$TAG"
fi

PARAMS=("ImageRepository=$REPO" "ImageTag=$TAG")
[ -n "${DOMAIN:-}" ] && PARAMS+=("DomainName=$DOMAIN")
[ -n "${ACME_EMAIL:-}" ] && PARAMS+=("AcmeEmail=$ACME_EMAIL")
[ -n "${SEED:-}" ] && PARAMS+=("Seed=$SEED")
[ -n "${INSTANCE_TYPE:-}" ] && PARAMS+=("InstanceType=$INSTANCE_TYPE")
if ! cfn describe-stacks --stack-name "$NAME" >/dev/null 2>&1; then
  # Resolve the AMI once; later deploys keep it so the instance is never replaced.
  AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
    --query Parameter.Value --output text)
  PARAMS+=("AmiId=$AMI")
  echo "==> Creating stack $NAME (AMI $AMI); ~5 minutes"
else
  echo "==> Updating stack $NAME"
fi

cfn deploy "${ROLE[@]}" --stack-name "$NAME" --template-file stack.yaml --capabilities CAPABILITY_IAM \
  --parameter-overrides "${PARAMS[@]}" --no-fail-on-empty-changeset

URL=$(cfn describe-stacks --stack-name "$NAME" \
  --query "Stacks[0].Outputs[?OutputKey=='Url'].OutputValue" --output text)

echo "==> Waiting for $URL/api/health to report version $TAG (certificate issuance / rollout)"
for _ in $(seq 60); do
  if curl -fsS --max-time 5 "$URL/api/health" 2>/dev/null | grep -q "\"version\":\"$TAG\""; then
    echo "==> Deployed: $URL  (image $TAG)"
    [ -n "${GITHUB_OUTPUT:-}" ] && { echo "url=$URL"; echo "tag=$TAG"; } >> "$GITHUB_OUTPUT"
    exit 0
  fi
  sleep 5
done
echo "$URL is not serving $TAG yet. Logs: aws logs tail /$NAME --follow" >&2
exit 1
