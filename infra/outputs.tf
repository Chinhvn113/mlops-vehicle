output "instance_id" {
  value = aws_instance.host.id
}

output "public_ip" {
  value = aws_eip.host.public_ip
}

output "domain" {
  value = local.domain
}

output "urls" {
  value = {
    api     = "https://api.${local.domain}"
    mlflow  = "https://mlflow.${local.domain}"
    grafana = "https://grafana.${local.domain}"
  }
}

output "bucket" {
  value = var.bucket_name
}

output "ssm_shell" {
  value = "aws ssm start-session --target ${aws_instance.host.id} --region ${var.region}"
}
