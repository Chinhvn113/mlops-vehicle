data "aws_availability_zones" "available" {
  state = "available"
}

# Amazon Linux 2023 (x86_64). AMI id is resolved once; later AMI updates do not replace the instance.
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

# ---------------------------------------------------------------- network
resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true
  tags                 = { Name = "${var.project}-vpc" }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id
  tags   = { Name = "${var.project}-igw" }
}

resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 8, 1)
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = false # the Elastic IP is the public address
  tags                    = { Name = "${var.project}-public" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }
  tags = { Name = "${var.project}-public" }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# Only HTTP/HTTPS in. No SSH: shell access is via SSM Session Manager.
resource "aws_security_group" "web" {
  name        = "${var.project}-web"
  description = "HTTP/HTTPS only; admin access via SSM"
  vpc_id      = aws_vpc.main.id
  tags        = { Name = "${var.project}-web" }
}

resource "aws_vpc_security_group_ingress_rule" "http" {
  security_group_id = aws_security_group.web.id
  description       = "HTTP (ACME challenge + redirect to HTTPS)"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_ingress_rule" "https" {
  security_group_id = aws_security_group.web.id
  description       = "HTTPS"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_egress_rule" "all" {
  security_group_id = aws_security_group.web.id
  description       = "Outbound (image pulls, GitHub, S3, SSM)"
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

# ---------------------------------------------------------------- storage
resource "aws_s3_bucket" "artifacts" {
  count         = var.create_bucket ? 1 : 0
  bucket        = var.bucket_name
  force_destroy = false
  tags          = { Name = var.bucket_name }
}

resource "aws_s3_bucket_public_access_block" "artifacts" {
  count                   = var.create_bucket ? 1 : 0
  bucket                  = aws_s3_bucket.artifacts[0].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "artifacts" {
  count  = var.create_bucket ? 1 : 0
  bucket = aws_s3_bucket.artifacts[0].id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  count  = var.create_bucket ? 1 : 0
  bucket = aws_s3_bucket.artifacts[0].id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "artifacts" {
  count  = var.create_bucket ? 1 : 0
  bucket = aws_s3_bucket.artifacts[0].id
  rule {
    id     = "expire-old-backups"
    status = "Enabled"
    filter {
      prefix = "backups/"
    }
    expiration {
      days = 30
    }
    noncurrent_version_expiration {
      noncurrent_days = 7
    }
  }
}

# ---------------------------------------------------------------- compute
# Two hosts (plan v2): `ci` = Jenkins + Harbor + Caddy, `k8s` = k3s (API, ArgoCD, MLflow, monitoring).
# `ci` is the v1 host (same instance, EIP and domain; see moved blocks), so nothing is replaced.
moved {
  from = aws_instance.host
  to   = aws_instance.node["ci"]
}

moved {
  from = aws_eip.host
  to   = aws_eip.node["ci"]
}

moved {
  from = aws_eip_association.host
  to   = aws_eip_association.node["ci"]
}

resource "aws_eip" "node" {
  for_each = var.hosts
  domain   = "vpc"
  tags     = { Name = each.key == "ci" ? "${var.project}-eip" : "${var.project}-${each.key}-eip" }
}

locals {
  domains = { for k, e in aws_eip.node : k => "${replace(e.public_ip, ".", "-")}.sslip.io" }
}

resource "aws_instance" "node" {
  for_each               = var.hosts
  ami                    = data.aws_ssm_parameter.al2023.value
  instance_type          = each.value.instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.web.id]
  iam_instance_profile   = "LabInstanceProfile" # pre-created by Learner Lab; no IAM resources here

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required" # IMDSv2 only
    http_put_response_hop_limit = 2          # containers/pods can reach IMDS (S3 via LabRole)
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = each.value.root_volume_gb
    encrypted             = true
    delete_on_termination = true
  }

  # v1 bootstrap is kept only for the existing `ci` host (ignored after creation anyway).
  # New hosts get no user_data: AL2023 ships the SSM agent and Ansible configures the rest.
  user_data = each.key == "ci" ? templatefile("${path.module}/user_data.sh.tftpl", {
    github_repo     = var.github_repo
    domain          = local.domains["ci"]
    bucket          = var.bucket_name
    region          = var.region
    compose_version = var.compose_version
    buildx_version  = var.buildx_version
  }) : null
  user_data_replace_on_change = false

  lifecycle {
    ignore_changes = [ami, user_data]
  }

  tags = { Name = each.key == "ci" ? "${var.project}-host" : "${var.project}-${each.key}", Role = each.key }
}

resource "aws_eip_association" "node" {
  for_each      = var.hosts
  instance_id   = aws_instance.node[each.key].id
  allocation_id = aws_eip.node[each.key].id
}
