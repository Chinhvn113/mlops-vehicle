output "instance_ids" {
  value = { for k, i in aws_instance.node : k => i.id }
}

output "public_ips" {
  value = { for k, e in aws_eip.node : k => e.public_ip }
}

output "domains" {
  value = local.domains
}

output "urls" {
  value = {
    jenkins = "https://jenkins.${local.domains["ci"]}"
    harbor  = "https://harbor.${local.domains["ci"]}"
    api     = "https://api.${local.domains["k8s"]}"
    argocd  = "https://argocd.${local.domains["k8s"]}"
    mlflow  = "https://mlflow.${local.domains["k8s"]}"
    grafana = "https://grafana.${local.domains["k8s"]}"
  }
}

output "bucket" {
  value = var.bucket_name
}

output "ssm_shell" {
  value = { for k, i in aws_instance.node : k => "aws ssm start-session --target ${i.id} --region ${var.region}" }
}
