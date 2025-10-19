# GitOps EKS Platform - Setup Guide

## Prerequisites

### Required Tools
- AWS CLI v2.x
- Terraform >= 1.5.0
- kubectl >= 1.28
- Helm >= 3.10
- Docker Desktop
- Git
- GitHub account
- AWS Account with appropriate permissions

### AWS Permissions Required
- EKS Full Access
- EC2 Full Access
- VPC Full Access
- IAM Create Roles
- S3 Full Access
- CloudWatch Logs
- Systems Manager

## Step 1: Clone Repository

```bash
git clone https://github.com/14Rahul/gitops-eks-project.git
cd gitops-eks-project
```

## Step 2: Configure AWS Credentials

```bash
aws configure
# Enter your AWS Access Key ID
# Enter your AWS Secret Access Key
# Default region: us-west-2
# Default output format: json
```

## Step 3: Create S3 Backend for Terraform State

```bash
# Create S3 bucket for Terraform state
aws s3api create-bucket \
    --bucket gitops-eks-terraform-state \
    --region us-west-2 \
    --create-bucket-configuration LocationConstraint=us-west-2

# Enable versioning
aws s3api put-bucket-versioning \
    --bucket gitops-eks-terraform-state \
    --versioning-configuration Status=Enabled

# Create DynamoDB table for state locking
aws dynamodb create-table \
    --table-name terraform-state-lock \
    --attribute-definitions AttributeName=LockID,AttributeType=S \
    --key-schema AttributeName=LockID,KeyType=HASH \
    --provisioned-throughput ReadCapacityUnits=5,WriteCapacityUnits=5 \
    --region us-west-2
```

## Step 4: Deploy Infrastructure with Terraform

```bash
cd terraform/environments/production

# Initialize Terraform
terraform init

# Review the plan
terraform plan -out=tfplan

# Apply the infrastructure
terraform apply tfplan

# This will create:
# - VPC with public/private subnets
# - EKS cluster with Bottlerocket nodes
# - Karpenter for autoscaling
# - ArgoCD for GitOps
# - KEDA for event-driven scaling
# - AWS Load Balancer Controller
```

## Step 5: Configure kubectl

```bash
# Update kubeconfig
aws eks update-kubeconfig --region us-west-2 --name gitops-eks-production

# Verify connection
kubectl get nodes
kubectl get pods -A
```

## Step 6: Access ArgoCD

```bash
# Get ArgoCD initial admin password
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d

# Port forward to access UI (for initial setup)
kubectl port-forward svc/argocd-server -n argocd 8080:443

# Access ArgoCD UI at https://localhost:8080
# Username: admin
# Password: <from above command>

# Change admin password
argocd account update-password
```

## Step 7: Configure ArgoCD Applications

```bash
# Apply app-of-apps pattern
kubectl apply -f argocd/apps/app-of-apps.yaml

# This will automatically deploy:
# - Frontend application
# - Backend API
# - PostgreSQL database
# - Redis cache
# - Monitoring stack
```

## Step 8: Create ECR Repositories

```bash
# Create ECR repositories for container images
aws ecr create-repository --repository-name gitops-eks-backend --region us-west-2
aws ecr create-repository --repository-name gitops-eks-frontend --region us-west-2

# Get registry URL
export ECR_REGISTRY=$(aws ecr get-login-password --region us-west-2 | docker login --username AWS --password-stdin)
```

## Step 9: Build and Push Application Images

```bash
# Backend
cd applications/backend
docker build -t gitops-eks-backend:latest .
docker tag gitops-eks-backend:latest $ECR_REGISTRY/gitops-eks-backend:latest
docker push $ECR_REGISTRY/gitops-eks-backend:latest

# Frontend
cd ../frontend
npm install
npm run build
docker build -t gitops-eks-frontend:latest .
docker tag gitops-eks-frontend:latest $ECR_REGISTRY/gitops-eks-frontend:latest
docker push $ECR_REGISTRY/gitops-eks-frontend:latest
```

## Step 10: Setup GitHub Actions Secrets

Go to GitHub repository settings and add these secrets:

```yaml
AWS_ACCESS_KEY_ID: <your-aws-access-key>
AWS_SECRET_ACCESS_KEY: <your-aws-secret-key>
ECR_REGISTRY: <your-ecr-registry-url>
SONAR_TOKEN: <sonarqube-token>
SNYK_TOKEN: <snyk-token>
ARGOCD_PASSWORD: <argocd-admin-password>
SLACK_WEBHOOK: <slack-webhook-url>
```

## Step 11: Configure DNS (Optional)

```bash
# Get ALB DNS name
kubectl get ingress main-ingress -o jsonpath='{.status.loadBalancer.ingress[0].hostname}'

# Create Route53 hosted zone and add records
# Point your domain to the ALB
```

## Step 12: Setup Monitoring

```bash
# Access Grafana
kubectl port-forward -n monitoring svc/grafana 3000:3000

# Default credentials:
# Username: admin
# Password: admin

# Import dashboards:
# - Kubernetes cluster monitoring: 12114
# - NGINX Ingress controller: 9614
# - PostgreSQL: 9628
```

## Step 13: Configure SonarQube

```bash
# Deploy SonarQube (if not using SaaS)
helm repo add sonarqube https://SonarSource.github.io/helm-chart-sonarqube
helm install sonarqube sonarqube/sonarqube -n sonarqube --create-namespace

# Access SonarQube
kubectl port-forward -n sonarqube svc/sonarqube-sonarqube 9000:9000

# Create project and generate token for GitHub Actions
```

## Step 14: Verify Deployment

```bash
# Check all pods are running
kubectl get pods -A

# Check ArgoCD applications
argocd app list

# Test application endpoints
curl https://api.gitops-eks.com/health
curl https://app.gitops-eks.com

# Check autoscaling
kubectl get hpa
kubectl get scaledobject
```

## Step 15: Enable Auto-sync in ArgoCD

```bash
# Enable auto-sync for production
argocd app set 3-tier-application --sync-policy automated --auto-prune --self-heal

# Set sync window (optional - for production)
argocd app set 3-tier-application --sync-window "* 2-4 * * *" --sync-window-apps frontend,backend
```

## Troubleshooting

### EKS Node Issues
```bash
# Check node status
kubectl get nodes
kubectl describe node <node-name>

# Check Karpenter logs
kubectl logs -n karpenter deploy/karpenter -f
```

### Application Issues
```bash
# Check pod logs
kubectl logs -n app-backend deploy/backend -f

# Describe pod for events
kubectl describe pod <pod-name> -n <namespace>

# Check service endpoints
kubectl get endpoints -A
```

### ArgoCD Sync Issues
```bash
# Check application status
argocd app get <app-name>

# Force sync
argocd app sync <app-name> --force

# Check ArgoCD logs
kubectl logs -n argocd deploy/argocd-server -f
```

### Database Connection Issues
```bash
# Check database pod
kubectl get pods -n app-database

# Test connection
kubectl exec -it deploy/backend -n app-backend -- python -c "import asyncpg; print('DB OK')"
```

## Security Checklist

- [ ] Change all default passwords
- [ ] Enable MFA for AWS accounts
- [ ] Rotate access keys regularly
- [ ] Review and restrict IAM permissions
- [ ] Enable AWS GuardDuty
- [ ] Configure network policies
- [ ] Enable pod security policies
- [ ] Scan images regularly
- [ ] Review RBAC permissions
- [ ] Enable audit logging

## Cleanup

To destroy all resources:

```bash
# Delete ArgoCD applications first
argocd app delete 3-tier-application --cascade

# Destroy infrastructure
cd terraform/environments/production
terraform destroy -auto-approve

# Delete ECR repositories
aws ecr delete-repository --repository-name gitops-eks-backend --force
aws ecr delete-repository --repository-name gitops-eks-frontend --force

# Delete S3 bucket
aws s3 rb s3://gitops-eks-terraform-state --force

# Delete DynamoDB table
aws dynamodb delete-table --table-name terraform-state-lock
```

## Next Steps

1. **Production Hardening**
   - Enable AWS WAF
   - Configure backup policies
   - Setup disaster recovery
   - Implement secret rotation

2. **Advanced Features**
   - Enable service mesh (Istio/Linkerd)
   - Implement progressive delivery (Flagger)
   - Setup multi-cluster deployment
   - Add AI/ML workloads

3. **Compliance**
   - Enable AWS Config rules
   - Implement CIS benchmarks
   - Setup compliance scanning
   - Generate audit reports

## Support

For issues or questions:
- Create an issue in GitHub repository
- Check AWS documentation
- Review ArgoCD documentation
- Consult Kubernetes documentation