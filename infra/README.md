# Deploying to AWS (Terraform)

```bash
aws configure                                  # or export AWS_PROFILE
cp infra/terraform.tfvars.example infra/terraform.tfvars   # set region etc.
infra/deploy.sh                                # build + push image, plan, apply; prints the URL
```

Re-run `infra/deploy.sh` to deploy a new version (the image is tagged with the git commit).
`AUTO_APPROVE=1` skips the confirmation prompt.

What gets created: VPC (public subnets + private subnets for the database), Application Load
Balancer, ECR repository, ECS Fargate service (1 task), RDS Postgres 16 (encrypted, 7-day backups,
deletion protection), the database credentials in Secrets Manager, CloudWatch logs.

| File | Contents |
|---|---|
| `network.tf` | VPC, subnets, security groups |
| `database.tf` | RDS, generated password, Secrets Manager secret |
| `ecs.tf` | ECR, cluster, task definition, service, IAM |
| `alb.tf` | Load balancer, target group, HTTP / optional HTTPS listeners |

Notes
- One task only: checks run as in-process background jobs.
- No NAT gateway: the task runs in a public subnet with a public IP but only accepts traffic from the
  load balancer. RDS is in private subnets, reachable only from the app.
- State is local (`infra/terraform.tfstate`, git-ignored) and contains the database password. For a
  team, switch to the S3 backend sketched in `versions.tf`.
- Rough cost at idle: ALB ~$16/mo + Fargate 0.5 vCPU/1 GB ~$18/mo + db.t4g.micro ~$12/mo + storage/logs.
- Logs: `aws logs tail /ecs/consort-check --follow`

Tear down: set `deletion_protection = false` in `database.tf` and apply, then
`terraform -chdir=infra destroy -var image_tag=x`. A final DB snapshot (`consort-check-final`) is kept.
