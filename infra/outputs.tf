output "url" {
  description = "Where the app is served (with HTTPS, point your domain's CNAME/alias at load_balancer_dns_name)."
  value       = "${local.use_https ? "https" : "http"}://${aws_lb.main.dns_name}"
}

output "load_balancer_dns_name" {
  value = aws_lb.main.dns_name
}

output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "log_group" {
  value = aws_cloudwatch_log_group.app.name
}

output "database_secret_arn" {
  value = aws_secretsmanager_secret.db.arn
}
