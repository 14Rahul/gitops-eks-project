variable "aws_region" {
  description = "AWS region for resources"
  type        = string
  default     = "us-west-2"
}

variable "project_name" {
  description = "Name of the project"
  type        = string
  default     = "gitops-eks"
}

variable "environment" {
  description = "Environment name"
  type        = string
  default     = "production"
}

variable "vpc_cidr" {
  description = "CIDR block for VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "owner" {
  description = "Owner of the resources"
  type        = string
  default     = "DevOps Team"
}

variable "cost_center" {
  description = "Cost center for billing"
  type        = string
  default     = "Engineering"
}

variable "github_org" {
  description = "GitHub organization or username"
  type        = string
  default     = "14Rahul"
}

variable "github_repo" {
  description = "GitHub repository name"
  type        = string
  default     = "gitops-eks-project"
}

variable "enable_bottlerocket" {
  description = "Use Bottlerocket OS for worker nodes"
  type        = bool
  default     = true
}