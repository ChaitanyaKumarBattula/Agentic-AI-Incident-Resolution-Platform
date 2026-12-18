resource "aws_cloudwatch_log_group" "eks" {
 name = "/aws/eks/${var.project_id}/cluster"
 retention_in_days = var.log_retention_days
}
module "vpc" {
 source = "./modules/vpc"
 name = var.project_id
 cidr = var.vpc_cidr
 region = var.aws_region
}
module "iam" {
 source = "./modules/iam"
 name = var.project_id
}
module "eks" {
 source = "./modules/eks"
 depends_on = [aws_cloudwatch_log_group.eks, module.iam]
 name = var.project_id
 cluster_role = module.iam.cluster_arn
 node_role = module.iam.node_arn
 subnets = module.vpc.app_subnets
 operator_cidr = var.operator_cidr
 instance_type = var.instance_type
 kubernetes_version = var.kubernetes_version
 node_max_per_zone = var.node_max_per_zone
}
module "alb" {
 source = "./modules/alb"
 name = var.project_id
 vpc_id = module.vpc.id
 subnets = module.vpc.public_subnets
 operator_cidr = var.operator_cidr
 certificate_arn = var.certificate_arn
}
module "ec2" {
 source = "./modules/ec2"
 node_asgs = module.eks.asg_names
 node_security_group = module.eks.security_group
 alb_security_group = module.alb.sg
 target_group = module.alb.target_group
}
module "rds" {
 source = "./modules/rds"
 name = var.project_id
 vpc_id = module.vpc.id
 subnets = module.vpc.data_subnets
 node_sg = module.eks.security_group
 instance_class = var.db_instance_class
 engine_version = var.postgres_version
 kms_key_arn = aws_kms_key.data.arn
 multi_az = var.db_multi_az
 backup_days = var.db_backup_days
}
module "redis" {
 source = "./modules/redis"
 name = var.project_id
 vpc_id = module.vpc.id
 subnets = module.vpc.data_subnets
 node_sg = module.eks.security_group
 node_type = var.redis_node_type
 engine_version = var.redis_version
 replicas = var.redis_replicas
}
module "s3" {
 source = "./modules/s3"
 name = var.project_id
 account = var.aws_account_id
 kms_key_arn = aws_kms_key.data.arn
 region = var.aws_region
}
module "ecr" {
 source = "./modules/ecr"
 name = var.project_id
}
module "secrets_manager" {
 source = "./modules/secrets_manager"
 name = var.project_id
 redis_password = module.redis.password
}
module "monitoring" {
 source = "./modules/monitoring"
 name = var.project_id
 alb_arn_suffix = split(":loadbalancer/",module.alb.arn)[1]
 target_arn_suffix = split(":",module.alb.target_group)[5]
 db_id = module.rds.id
}
resource "aws_cloudwatch_metric_alarm" "redis_memory" {
  count = var.redis_replicas + 1
  alarm_name = "${var.project_id}-redis-memory-${count.index + 1}"
  namespace = "AWS/ElastiCache"
  metric_name = "DatabaseMemoryUsagePercentage"
  dimensions = { CacheClusterId = sort(tolist(module.redis.member_clusters))[count.index] }
  statistic = "Maximum"
  period = 300
  evaluation_periods = 2
  threshold = 80
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data = "notBreaching"
}

resource "aws_kms_key" "data" {
 description = "P05 encrypted incident data and model artifacts"
 enable_key_rotation = true
 deletion_window_in_days = 7
}
resource "aws_kms_alias" "data" {
 name = "alias/${var.project_id}-data"
 target_key_id = aws_kms_key.data.key_id
}
