# GitOps EKS Platform - Senior DevOps Project

## Project Overview
This project demonstrates a production-grade GitOps implementation on AWS EKS with advanced DevOps practices, suitable for senior-level DevOps engineering positions.

## Architecture Components

### Infrastructure Layer
- **AWS EKS**: Managed Kubernetes cluster with multiple node groups
- **Karpenter**: Intelligent cluster autoscaling for optimal resource utilization
- **Bottlerocket OS**: Security-focused container-optimized OS for worker nodes
- **VPC**: Multi-AZ deployment with public/private subnets
- **ALB**: Application Load Balancer for ingress traffic

### GitOps & Deployment
- **ArgoCD**: GitOps continuous delivery for Kubernetes
- **Terraform**: Infrastructure as Code for AWS resources
- **GitHub Actions**: CI/CD pipelines with multi-stage deployments

### Application Stack
- **Frontend**: React.js with modern UI/UX (Material-UI)
- **Backend**: Python FastAPI with async support
- **Database**: PostgreSQL with persistent storage
- **Redis**: Caching layer for performance

### Observability & Security
- **KEDA**: Event-driven autoscaling based on metrics
- **Prometheus & Grafana**: Metrics and visualization
- **SonarQube**: Code quality and security analysis
- **Trivy**: Container vulnerability scanning
- **OPA**: Policy as Code for security compliance

## Repository Structure

```
gitops-eks-project/
├── terraform/                 # Infrastructure as Code
│   ├── modules/              # Reusable Terraform modules
│   │   ├── eks/             # EKS cluster module
│   │   ├── karpenter/       # Karpenter autoscaler
│   │   ├── networking/      # VPC and networking
│   │   └── addons/          # EKS addons (ALB, EBS CSI, etc.)
│   └── environments/         # Environment-specific configs
│       ├── dev/
│       ├── staging/
│       └── production/
├── applications/             # 3-tier application source code
│   ├── frontend/            # React.js application
│   ├── backend/             # Python FastAPI service
│   └── database/            # Database migrations and schemas
├── k8s-manifests/           # Kubernetes manifests
│   ├── base/                # Base configurations
│   ├── overlays/            # Environment-specific overlays
│   ├── monitoring/          # Observability stack
│   └── security/            # Security policies
├── argocd/                  # ArgoCD configurations
│   ├── apps/                # Application definitions
│   └── projects/            # ArgoCD projects
├── ci-cd/                   # CI/CD pipeline definitions
│   ├── github-actions/      # GitHub Actions workflows
│   └── scripts/             # Build and deployment scripts
└── docs/                    # Documentation and diagrams
```

## Branching Strategy

### Main Branches
- `main`: Production-ready code
- `develop`: Integration branch for features
- `staging`: Pre-production testing

### Supporting Branches
- `feature/*`: New features
- `hotfix/*`: Production fixes
- `release/*`: Release preparation

### GitFlow Process
1. Feature development in `feature/*` branches
2. Merge to `develop` for integration testing
3. Promote to `staging` for UAT
4. Release to `main` for production

## Getting Started

### Prerequisites
- AWS Account with appropriate permissions
- Terraform >= 1.5.0
- kubectl >= 1.28
- AWS CLI configured
- GitHub account with repository access
- Docker Desktop for local development

### Quick Start
1. Clone the repository
2. Configure AWS credentials
3. Initialize Terraform
4. Deploy infrastructure
5. Install ArgoCD
6. Deploy applications

Detailed instructions in `/docs/setup-guide.md`

## Key Features

### Advanced DevOps Practices
- **GitOps**: Declarative infrastructure and application deployment
- **IaC**: Complete infrastructure automation with Terraform
- **CI/CD**: Multi-stage pipelines with automated testing
- **Security**: Shift-left security with vulnerability scanning
- **Observability**: Full-stack monitoring and alerting
- **Scalability**: Automatic scaling based on workload
- **Cost Optimization**: Spot instances with Karpenter
- **Compliance**: Policy enforcement with OPA

## Contact & Support
For questions or contributions, please open an issue or submit a pull request.