# Production Environment Configuration
# Complete EKS setup with Karpenter, Bottlerocket, and GitOps

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.23"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.11"
    }
  }

  # Backend configuration for state management
  backend "s3" {
    bucket         = "gitops-eks-terraform-state"
    key            = "production/terraform.tfstate"
    region         = "us-west-2"
    encrypt        = true
    dynamodb_table = "terraform-state-lock"
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = local.common_tags
  }
}

# Kubernetes provider configuration
provider "kubernetes" {
  host                   = module.eks.cluster_endpoint
  cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority_data)

  exec {
    api_version = "client.authentication.k8s.io/v1beta1"
    command     = "aws"
    args = ["eks", "get-token", "--cluster-name", local.cluster_name]
  }
}

# Helm provider configuration
provider "helm" {
  kubernetes {
    host                   = module.eks.cluster_endpoint
    cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority_data)

    exec {
      api_version = "client.authentication.k8s.io/v1beta1"
      command     = "aws"
      args = ["eks", "get-token", "--cluster-name", local.cluster_name]
    }
  }
}

locals {
  cluster_name = "${var.project_name}-${var.environment}"

  common_tags = {
    Environment = var.environment
    Project     = var.project_name
    ManagedBy   = "Terraform"
    Owner       = var.owner
    CostCenter  = var.cost_center
    GitRepo     = "https://github.com/${var.github_org}/${var.github_repo}"
  }
}

# VPC and Networking
module "networking" {
  source = "../../modules/networking"

  cluster_name       = local.cluster_name
  vpc_cidr          = var.vpc_cidr
  enable_nat_gateway = true
  aws_region        = var.aws_region
  tags              = local.common_tags
}

# EKS Cluster with Bottlerocket
module "eks" {
  source = "../../modules/eks"

  cluster_name    = local.cluster_name
  cluster_version = "1.31"

  vpc_id             = module.networking.vpc_id
  private_subnet_ids = module.networking.private_subnet_ids
  public_subnet_ids  = module.networking.public_subnet_ids

  enable_karpenter    = true
  enable_bottlerocket = true

  node_group_min_size     = 2
  node_group_max_size     = 10
  node_group_desired_size = 3
  node_instance_types     = ["t3.large", "t3.xlarge"]

  tags = local.common_tags
}

# Karpenter for Advanced Autoscaling
module "karpenter" {
  source = "../../modules/karpenter"

  cluster_name      = local.cluster_name
  cluster_endpoint  = module.eks.cluster_endpoint
  oidc_provider_arn = module.eks.oidc_provider_arn
  oidc_provider_url = module.eks.cluster_oidc_issuer_url

  tags = local.common_tags
}

# Install Karpenter using Helm
resource "helm_release" "karpenter" {
  namespace        = "karpenter"
  create_namespace = true

  name       = "karpenter"
  repository = "oci://public.ecr.aws/karpenter"
  chart      = "karpenter"
  version    = "v0.33.0"

  values = [
    yamlencode({
      serviceAccount = {
        annotations = {
          "eks.amazonaws.com/role-arn" = module.karpenter.karpenter_controller_role_arn
        }
      }
      settings = {
        clusterName = local.cluster_name
        clusterEndpoint = module.eks.cluster_endpoint
        interruptionQueueName = module.karpenter.karpenter_interruption_queue_name
        aws = {
          defaultInstanceProfile = module.karpenter.karpenter_instance_profile_name
        }
      }
    })
  ]

  depends_on = [module.eks]
}

# AWS Load Balancer Controller for ALB Ingress
module "aws_load_balancer_controller" {
  source = "../../modules/addons/aws-load-balancer-controller"

  cluster_name      = local.cluster_name
  oidc_provider_arn = module.eks.oidc_provider_arn
  oidc_provider_url = module.eks.cluster_oidc_issuer_url

  tags = local.common_tags

  depends_on = [module.eks]
}

# EBS CSI Driver for Persistent Volumes
module "ebs_csi_driver" {
  source = "../../modules/addons/ebs-csi-driver"

  cluster_name      = local.cluster_name
  oidc_provider_arn = module.eks.oidc_provider_arn
  oidc_provider_url = module.eks.cluster_oidc_issuer_url

  tags = local.common_tags

  depends_on = [module.eks]
}

# ArgoCD for GitOps
resource "helm_release" "argocd" {
  namespace        = "argocd"
  create_namespace = true

  name       = "argocd"
  repository = "https://argoproj.github.io/argo-helm"
  chart      = "argo-cd"
  version    = "5.51.4"

  values = [
    file("${path.module}/argocd-values.yaml")
  ]

  depends_on = [module.eks]
}

# KEDA for Event-Driven Autoscaling
resource "helm_release" "keda" {
  namespace        = "keda"
  create_namespace = true

  name       = "keda"
  repository = "https://kedacore.github.io/charts"
  chart      = "keda"
  version    = "2.13.0"

  depends_on = [module.eks]
}

# Metrics Server for HPA
resource "helm_release" "metrics_server" {
  namespace = "kube-system"

  name       = "metrics-server"
  repository = "https://kubernetes-sigs.github.io/metrics-server/"
  chart      = "metrics-server"
  version    = "3.11.0"

  set {
    name  = "args[0]"
    value = "--kubelet-insecure-tls"
  }

  depends_on = [module.eks]
}

# Create Karpenter Provisioner for Spot Instances
resource "kubectl_manifest" "karpenter_provisioner" {
  yaml_body = yamlencode({
    apiVersion = "karpenter.sh/v1alpha5"
    kind       = "Provisioner"
    metadata = {
      name = "default"
    }
    spec = {
      requirements = [
        {
          key      = "karpenter.sh/capacity-type"
          operator = "In"
          values   = ["spot", "on-demand"]
        },
        {
          key      = "node.kubernetes.io/instance-type"
          operator = "In"
          values = [
            "t3.medium", "t3.large", "t3.xlarge",
            "t3a.medium", "t3a.large", "t3a.xlarge",
            "c5.large", "c5.xlarge", "c5.2xlarge",
            "m5.large", "m5.xlarge", "m5.2xlarge"
          ]
        }
      ]
      limits = {
        resources = {
          cpu    = "1000"
          memory = "1000Gi"
        }
      }
      providerRef = {
        name = "default"
      }
      ttlSecondsAfterEmpty = 30
      ttlSecondsUntilExpired = 2592000
    }
  })

  depends_on = [helm_release.karpenter]
}

# Create AWSNodePool for Karpenter with Bottlerocket
resource "kubectl_manifest" "karpenter_node_pool" {
  yaml_body = yamlencode({
    apiVersion = "karpenter.k8s.aws/v1alpha1"
    kind       = "AWSNodePool"
    metadata = {
      name = "default"
    }
    spec = {
      subnetSelectorTags = {
        "karpenter.sh/discovery" = local.cluster_name
      }
      securityGroupSelectorTags = {
        "karpenter.sh/discovery" = local.cluster_name
      }
      instanceStorePolicy = "RAID0"
      amiFamily = var.enable_bottlerocket ? "Bottlerocket" : "AL2"
      userData = var.enable_bottlerocket ? base64encode(<<-EOT
        [settings.kubernetes]
        cluster-name = "${local.cluster_name}"
        api-server = "${module.eks.cluster_endpoint}"
        cluster-certificate = "${module.eks.cluster_certificate_authority_data}"
        cluster-dns-ip = "172.20.0.10"
        EOT
      ) : ""
      instanceProfile = module.karpenter.karpenter_instance_profile_name
      tags = local.common_tags
    }
  })

  depends_on = [kubectl_manifest.karpenter_provisioner]
}