variable "region" {
  type    = string
  default = "us-east-1"
}

variable "project" {
  type    = string
  default = "mlops-vehicle"
}

variable "instance_type" {
  description = "Learner Lab allows nano..large"
  type        = string
  default     = "t3.large"
}

variable "root_volume_gb" {
  type    = number
  default = 40
}

variable "github_repo" {
  description = "owner/name of the public GitHub repository (cloned by the instance)"
  type        = string
}

variable "create_bucket" {
  description = "Create the S3 bucket with Terraform. Set false if the lab denies it and create it with the CLI (scripts/create-bucket)."
  type        = bool
  default     = true
}

variable "bucket_name" {
  description = "S3 bucket for MLflow artifacts and backups (globally unique)"
  type        = string
}

variable "vpc_cidr" {
  type    = string
  default = "10.42.0.0/16"
}

variable "compose_version" {
  description = "docker compose plugin version installed on the host"
  type        = string
  default     = "v5.8.1"
}
