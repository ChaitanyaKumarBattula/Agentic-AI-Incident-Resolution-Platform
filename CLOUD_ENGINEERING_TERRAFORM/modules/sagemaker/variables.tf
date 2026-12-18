variable "name" {
  type = string
}
variable "enabled" {
  type = bool
}
variable "image" {
  type = string
}
variable "bucket" {
  type = string
}
variable "model_keys" {
  type = map(string)
}
variable "execution_role_arn" {
  type = string
}
variable "instance_type" {
  type = string
}
