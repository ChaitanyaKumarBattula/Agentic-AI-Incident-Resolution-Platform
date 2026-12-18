# SageMaker's role reads only this project's model objects and ECR repository.
resource "aws_iam_role" "sagemaker" {
  name = "${var.project_id}-sagemaker"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "sagemaker.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}
resource "aws_iam_role_policy" "sagemaker" {
  role = aws_iam_role.sagemaker.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
      { Effect = "Allow", Action = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"], Resource = "arn:aws:ecr:${var.aws_region}:${var.aws_account_id}:repository/${module.ecr.name}" },
      { Effect = "Allow", Action = ["kms:Decrypt"], Resource = aws_kms_key.data.arn },
      { Effect = "Allow", Action = ["s3:GetObject"], Resource = "arn:aws:s3:::${module.s3.bucket}/models/*" },
      { Effect = "Allow", Action = ["s3:ListBucket", "s3:GetBucketLocation"], Resource = "arn:aws:s3:::${module.s3.bucket}" },
      { Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"], Resource = "arn:aws:logs:${var.aws_region}:${var.aws_account_id}:log-group:/aws/sagemaker/*" },
      { Effect = "Allow", Action = ["cloudwatch:PutMetricData"], Resource = "*" }
    ]
  })
}
module "sagemaker" {
  source             = "./modules/sagemaker"
  name               = var.project_id
  enabled            = var.deploy_endpoints
  image              = var.inference_image
  bucket             = module.s3.bucket
  model_keys         = var.model_keys
  execution_role_arn = aws_iam_role.sagemaker.arn
  instance_type      = var.sagemaker_instance
  depends_on         = [aws_iam_role_policy.sagemaker, aws_cloudwatch_log_group.sagemaker]
}
resource "aws_cloudwatch_log_group" "sagemaker" {
  for_each          = toset(["incident"])
  name              = "/aws/sagemaker/Endpoints/${var.project_id}-${each.key}"
  retention_in_days = var.log_retention_days
}
resource "aws_cloudwatch_metric_alarm" "sagemaker_errors" {
  for_each            = module.sagemaker.endpoints
  alarm_name          = "${var.project_id}-${lower(each.key)}-model-errors"
  namespace           = "AWS/SageMaker"
  metric_name         = "Invocation5XXErrors"
  dimensions          = { EndpointName = each.value, VariantName = "primary" }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
}
