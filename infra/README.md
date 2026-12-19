# Deploying to AWS (CloudFormation)

```bash
aws configure            # or export AWS_PROFILE / AWS_REGION
infra/deploy.sh          # builds the image, pushes to ECR, deploys; prints the URL
```

Options (environment variables): `STACK_NAME` (default `consort-check`), `AWS_REGION`,
`CERTIFICATE_ARN` (ACM cert in the same region → HTTPS, HTTP redirects), `SEED=1` (demo data,
including the public `demo@example.com` login — leave off for real use).
Re-run the script to deploy a new version.

| Stack | Template | Contents |
|---|---|---|
| `consort-check-ecr` | `ecr.yaml` | ECR repository (immutable tags, keeps 10 images) |
| `consort-check` | `app.yaml` | VPC, ALB, ECS Fargate service (1 task), RDS Postgres 16, DB credentials in Secrets Manager, CloudWatch logs |

Notes
- One task only: checks run as in-process background jobs.
- RDS is in private subnets, reachable only from the app's security group. Deleting the stack keeps a final snapshot.
- No NAT gateway: the task runs in a public subnet with a public IP, but only accepts traffic from the load balancer.
- Rough cost at idle: ALB ~$16/mo + Fargate 0.5 vCPU/1 GB ~$18/mo + db.t4g.micro ~$12/mo + storage/logs.
- Logs: `aws logs tail /ecs/consort-check --follow`

Tear down: `aws cloudformation delete-stack --stack-name consort-check`, wait, then the same for `consort-check-ecr`.
