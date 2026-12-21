# Deploying to one EC2 instance (CloudFormation)

The cheap, simple alternative to the Fargate/RDS setup in `infra/`: one EC2 instance runs the
app, Postgres and Caddy with Docker Compose. Caddy gets a Let's Encrypt certificate, so the app
is served on HTTPS (and WebSockets on WSS).

```bash
aws configure                                   # or export AWS_PROFILE / AWS_REGION
AWS_REGION=eu-west-1 infra/ec2/deploy.sh        # prints https://<ip>.sslip.io
```

Optional environment variables: `DOMAIN` (a hostname with an A record pointing at the stack's
`ElasticIp` output; without it `<ip-with-dashes>.sslip.io` is used), `ACME_EMAIL`,
`SEED=1` (demo data, including a demo user with a public password), `INSTANCE_TYPE`
(default `t3.small`), `STACK_NAME` (default `consort-check-ec2`).

Re-run `deploy.sh` to ship a new version: it pushes an image tagged with the git commit and
updates the stack. cfn-hup on the instance applies the change (pull + `docker compose up`) within
about a minute. It does not stop or replace the instance.

`/api/health` returns the deployed image tag as `version`, and `deploy.sh` waits until the new tag
is the one answering.

## CI/CD (GitHub Actions)

`.github/workflows/ci.yml` runs backend and frontend tests in parallel. Then it runs the integration
tests and the Playwright tests, each against its own docker-compose stack. On pushes to `main` it
also deploys with `deploy.sh` and checks `/api/health` for the new version. If the instance is
stopped, the workflow starts it first.

The deploy job has no stored AWS keys: it assumes a role through GitHub OIDC. One-time setup:

```bash
aws cloudformation deploy --stack-name consort-check-github-oidc \
  --template-file infra/github-oidc.yaml --capabilities CAPABILITY_NAMED_IAM \
  --region us-east-1   # add --parameter-overrides CreateOidcProvider=false if the account already has the GitHub provider
aws cloudformation describe-stacks --stack-name consort-check-github-oidc --region us-east-1 \
  --query 'Stacks[0].Outputs' --output table
gh variable set AWS_DEPLOY_ROLE_ARN --body <DeployRoleArn>
gh variable set AWS_CFN_ROLE_ARN --body <CfnExecutionRoleArn>
gh variable set AWS_REGION --body us-east-1   # optional, us-east-1 is the default
```

The role trusts only jobs in the repository's `production` environment. In the repository settings,
under Environments, you can make that environment require approval before each deploy. The role can
push to the ECR repository and drive the two stacks. CloudFormation creates the resources with the
separate `CfnExecutionRole`.

| File | Contents |
|---|---|
| `ecr.yaml` | ECR repository (separate stack, because the image must exist before the instance boots) |
| `../github-oidc.yaml` | GitHub OIDC provider, the role the deploy job assumes, and the CloudFormation execution role |
| `stack.yaml` | VPC + public subnet, security group (80/443 only), Elastic IP, EC2 instance with IAM role, encrypted data volume for Postgres, Postgres password in Secrets Manager, CloudWatch log group |

Notes
- No SSH port. For a shell: `aws ssm start-session --target <InstanceId>` (needs the Session Manager plugin). Files are in `/opt/consort`.
- Logs from all three containers: `aws logs tail /consort-check-ec2 --follow`
- Postgres data is on its own EBS volume mounted at `/data`. Deleting the stack keeps a snapshot of it.
- Rough cost: t3.small ~$15/mo, plus 40 GB gp3 ~$3, public IPv4 ~$3.6, secret $0.40.
- Single instance: no redundancy. Back up beyond the deletion snapshot if the data matters (for example with a DLM snapshot policy).

Tear down: `aws cloudformation delete-stack --stack-name consort-check-ec2`, then the same for
`consort-check-ec2-ecr`. Delete the data-volume snapshot by hand if you don't need it.
