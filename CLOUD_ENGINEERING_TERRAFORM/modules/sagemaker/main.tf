# The first infrastructure apply deliberately has no endpoints; immutable
# image digest and real S3 object keys are discovered by the deployment runner.
locals {
  ids = var.enabled ? toset(["INCIDENT"]) : toset([])
}
resource "aws_sagemaker_model" "model" {
  for_each           = local.ids
  name               = "${var.name}-${lower(each.key)}-${substr(sha256("${var.image}|${var.model_keys[each.key]}"), 0, 12)}"
  execution_role_arn = var.execution_role_arn
  enable_network_isolation = true
  primary_container {
    image          = var.image
    model_data_url = "s3://${var.bucket}/${var.model_keys[each.key]}"
    environment    = { MODEL_ID = each.key }
  }
  lifecycle {
    create_before_destroy = true
    precondition {
      condition     = can(regex("@sha256:[a-f0-9]{64}$", var.image))
      error_message = "Supply a pushed, digest-pinned inference image."
    }
  }
}
resource "aws_sagemaker_endpoint_configuration" "config" {
  for_each    = local.ids
  name_prefix = "${var.name}-${lower(each.key)}-"
  production_variants {
    variant_name           = "primary"
    model_name             = aws_sagemaker_model.model[each.key].name
    initial_instance_count = 1
    instance_type          = var.instance_type
  }
  lifecycle {
    create_before_destroy = true
  }
}
resource "aws_sagemaker_endpoint" "endpoint" {
  for_each             = local.ids
  name                 = "${var.name}-${lower(each.key)}"
  endpoint_config_name = aws_sagemaker_endpoint_configuration.config[each.key].name
}
