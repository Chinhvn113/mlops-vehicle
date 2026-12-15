# One small EC2 host running the API image with Docker (demo / smoke of a release outside k3s).
# Separate state from infra/ (the two-host platform). Image: built locally, pushed to ECR
# (scripts/demo_vm.sh push); the host pulls it on boot and on `scripts/demo_vm.sh restart`.
terraform {
  required_version = ">= 1.9.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 6.75.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "= 3.8.1"
    }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = "mlops-vehicle", Stack = "demo-vm", ManagedBy = "terraform" }
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "instance_type" {
  type    = string
  default = "t3.medium"
}

variable "allowed_cidr" {
  description = "Who may reach port 80. The API itself requires X-API-Key on /predict."
  type        = string
  default     = "0.0.0.0/0"
}

data "aws_vpc" "default" {
  default = true
}

data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_ecr_repository" "api" {
  name                 = "mlops-vehicle/api"
  image_tag_mutability = "MUTABLE"
  force_delete         = true
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "random_password" "api_key" {
  length  = 40
  special = false
}

resource "aws_ssm_parameter" "api_key" {
  name  = "/mlops-demo/api_key"
  type  = "SecureString"
  value = random_password.api_key.result
}

resource "aws_security_group" "demo" {
  name_prefix = "mlops-demo-"
  vpc_id      = data.aws_vpc.default.id
}

resource "aws_vpc_security_group_ingress_rule" "http" {
  security_group_id = aws_security_group.demo.id
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = var.allowed_cidr
}

resource "aws_vpc_security_group_egress_rule" "all" {
  security_group_id = aws_security_group.demo.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_instance" "demo" {
  ami                         = data.aws_ssm_parameter.al2023.value
  instance_type               = var.instance_type
  iam_instance_profile        = "LabInstanceProfile" # pre-created by Learner Lab (ECR pull, SSM)
  vpc_security_group_ids      = [aws_security_group.demo.id]
  associate_public_ip_address = true
  user_data_replace_on_change = true
  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    region    = var.region
    registry  = split("/", aws_ecr_repository.api.repository_url)[0]
    image     = "${aws_ecr_repository.api.repository_url}:demo"
    key_param = aws_ssm_parameter.api_key.name
  })
  metadata_options {
    http_tokens = "required"
  }
  root_block_device {
    volume_size = 20
    volume_type = "gp3"
    encrypted   = true
  }
  tags = { Name = "mlops-demo" }
  lifecycle {
    ignore_changes = [ami]
  }
}

output "instance_id" {
  value = aws_instance.demo.id
}

output "url" {
  value = "http://${aws_instance.demo.public_ip}"
}

output "ecr_repository" {
  value = aws_ecr_repository.api.repository_url
}

output "api_key_parameter" {
  value = aws_ssm_parameter.api_key.name
}
