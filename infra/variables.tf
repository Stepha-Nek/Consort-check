variable "region" {
  description = "AWS region to deploy to."
  type        = string
}

variable "name" {
  description = "Name prefix for all resources."
  type        = string
  default     = "consort-check"
}

variable "image_tag" {
  description = "Tag of the image in the ECR repository to run (deploy.sh sets it to the git commit)."
  type        = string
}

variable "certificate_arn" {
  description = "Optional ACM certificate ARN (same region). If set, the app is served on HTTPS and HTTP redirects to it."
  type        = string
  default     = ""
}

variable "seed" {
  description = "Add the demo data, including the demo@example.com user whose password is public. Keep false for real use."
  type        = bool
  default     = false
}

variable "task_cpu" {
  type    = number
  default = 512
}

variable "task_memory" {
  type    = number
  default = 1024
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "db_allocated_storage" {
  type    = number
  default = 20
}
