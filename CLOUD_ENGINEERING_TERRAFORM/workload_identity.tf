# The application receives an IAM identity for endpoint invocation, not AWS keys.
resource "aws_iam_role" "p05_app" {
  name = "${var.project_id}-app"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "pods.eks.amazonaws.com" }, Action = ["sts:AssumeRole", "sts:TagSession"] }]
  })
}
resource "aws_iam_role_policy" "p05_app" {
  role = aws_iam_role.p05_app.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow", Action = ["sagemaker:InvokeEndpoint"],
      Resource = [for id in ["incident"] : "arn:aws:sagemaker:${var.aws_region}:${var.aws_account_id}:endpoint/${var.project_id}-${id}"]
    }]
  })
}
resource "aws_eks_pod_identity_association" "p05_app" {
  cluster_name    = module.eks.name
  namespace       = "p05"
  service_account = "p05-app"
  role_arn        = aws_iam_role.p05_app.arn
  depends_on      = [module.eks, aws_iam_role_policy.p05_app]
}
# The repository owner supplies the existing account-specific GitHub OIDC provider.
# CD publishes only to this ECR repository; it cannot apply Terraform or mutate AWS workloads.
resource "aws_iam_role" "github_release" {
  count = var.github_repository != "" && var.github_oidc_provider_arn != "" ? 1 : 0
  name = "${var.project_id}-github-release"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = { Federated = var.github_oidc_provider_arn }
      Action = "sts:AssumeRoleWithWebIdentity"
      Condition = { StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
        "token.actions.githubusercontent.com:sub" = "repo:${var.github_repository}:environment:aws-release"
      } }
    }]
  })
}
resource "aws_iam_role_policy" "github_release" {
  count = length(aws_iam_role.github_release)
  role = aws_iam_role.github_release[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
      { Effect = "Allow", Action = ["ecr:BatchCheckLayerAvailability","ecr:InitiateLayerUpload","ecr:UploadLayerPart","ecr:CompleteLayerUpload","ecr:PutImage","ecr:DescribeImages","ecr:BatchGetImage","ecr:GetDownloadUrlForLayer"], Resource = "arn:aws:ecr:${var.aws_region}:${var.aws_account_id}:repository/${module.ecr.name}" }
    ]
  })
}
