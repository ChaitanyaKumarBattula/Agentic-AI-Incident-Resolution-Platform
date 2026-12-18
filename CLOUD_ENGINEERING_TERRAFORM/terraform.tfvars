# Actual CPU-oriented deployment defaults, not invented resource identifiers.
project_id         = "p05-agentic"
aws_region         = "ap-south-1"
vpc_cidr           = "10.75.0.0/16"
instance_type      = "m6i.xlarge"
node_max_per_zone  = 2
kubernetes_version = "1.35"
postgres_version   = "17"
db_instance_class  = "db.t4g.medium"
db_multi_az        = true
db_backup_days     = 7
redis_version      = "7.1"
redis_node_type    = "cache.t4g.small"
redis_replicas     = 1
log_retention_days = 7
sagemaker_instance = "ml.m5.large"
# Blank ACM/domain means restricted HTTP health + encrypted kubectl tunnel only.
certificate_arn    = ""
application_domain = ""
# Optional CD role: exact real repository and existing AWS OIDC provider ARN.
github_repository = ""
github_oidc_provider_arn = ""
