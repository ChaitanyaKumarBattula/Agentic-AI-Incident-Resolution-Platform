output "endpoints" {
  value = { for k, v in aws_sagemaker_endpoint.endpoint : k => v.name }
}
