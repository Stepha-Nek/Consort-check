#!/usr/bin/env bash
# Build the image, push it to ECR and apply the Terraform config.
#
#   infra/deploy.sh                 # shows the plan and asks before applying
#   AUTO_APPROVE=1 infra/deploy.sh  # no prompt
#
# Needs: Terraform, AWS CLI v2 with credentials, Docker. Settings go in
# infra/terraform.tfvars (see terraform.tfvars.example); `region` is required.
set -euo pipefail

cd "$(dirname "$0")"
tf() { terraform "$@"; }

tf init -input=false

# Tags are immutable: commit hash, plus a timestamp if the tree has local changes.
TAG=$(git rev-parse --short HEAD)
git diff --quiet HEAD -- .. || TAG="$TAG-dirty-$(date +%Y%m%d%H%M%S)"

echo "==> Image repository"
tf apply -input=false -auto-approve -var "image_tag=$TAG" \
  -target=aws_ecr_repository.app -target=aws_ecr_lifecycle_policy.app
REPO_URL=$(tf output -raw ecr_repository_url)
REGION=${REPO_URL#*.dkr.ecr.}; REGION=${REGION%%.*}
IMAGE="$REPO_URL:$TAG"

if aws ecr describe-images --region "$REGION" --repository-name "${REPO_URL#*/}" \
     --image-ids imageTag="$TAG" >/dev/null 2>&1; then
  echo "==> Image $IMAGE already pushed"
else
  echo "==> Building and pushing $IMAGE"
  aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${REPO_URL%%/*}"
  docker build --platform linux/amd64 -t "$IMAGE" ..
  docker push "$IMAGE"
fi

echo "==> Everything else (the first run takes ~15 minutes, mostly RDS)"
tf apply -input=false -var "image_tag=$TAG" ${AUTO_APPROVE:+-auto-approve}

echo "==> Deployed: $(tf output -raw url)"
