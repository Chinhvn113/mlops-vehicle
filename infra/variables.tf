variable "region" {
  type    = string
  default = "us-east-1"
}

variable "project" {
  type    = string
  default = "mlops-vehicle"
}

variable "hosts" {
  description = "Hosts by role. Learner Lab allows nano..large. Disk kept small: no training on EC2."
  type = map(object({
    instance_type  = string
    root_volume_gb = number
  }))
  default = {
    ci  = { instance_type = "t3.large", root_volume_gb = 40 } # Jenkins, Harbor, Caddy
    k8s = { instance_type = "t3.large", root_volume_gb = 40 } # k3s
  }
}

variable "github_repo" {
  description = "owner/name of the public GitHub repository (cloned by the instance)"
  type        = string
}

variable "create_bucket" {
  description = "Create the S3 bucket with Terraform. Set false if the lab denies it and use scripts/create_bucket.sh (Learner Lab SCP denies s3:GetBucketObjectLockConfiguration)."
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

variable "buildx_version" {
  description = "docker buildx plugin version installed on the host"
  type        = string
  default     = "v0.39.1"
}
