# GitOps EKS Platform - Architecture Documentation

## Table of Contents
1. [Architecture Overview](#architecture-overview)
2. [Deployment Flow](#deployment-flow)
3. [Technology Stack](#technology-stack)
4. [Infrastructure Components](#infrastructure-components)
5. [Application Architecture](#application-architecture)
6. [Security Architecture](#security-architecture)
7. [Monitoring & Observability](#monitoring--observability)
8. [Disaster Recovery](#disaster-recovery)

## Architecture Overview

```mermaid
graph TB
    subgraph "Developer Workflow"
        DEV[Developer] --> GIT[GitHub Repository]
    end

    subgraph "CI/CD Pipeline"
        GIT --> GHA[GitHub Actions]
        GHA --> SQ[SonarQube]
        GHA --> TRIVY[Trivy Scanner]
        GHA --> ECR[Amazon ECR]
    end

    subgraph "GitOps"
        ARGO[ArgoCD] --> GIT
        ARGO --> K8S[EKS Cluster]
    end

    subgraph "AWS Infrastructure"
        subgraph "Networking"
            IGW[Internet Gateway]
            ALB[Application Load Balancer]
            NAT[NAT Gateway]
        end

        subgraph "EKS Cluster"
            subgraph "Control Plane"
                API[API Server]
                ETCD[etcd]
                SCHED[Scheduler]
            end

            subgraph "Data Plane"
                subgraph "Node Groups"
                    BR[Bottlerocket Nodes]
                    KARP[Karpenter Nodes]
                end

                subgraph "Workloads"
                    FE[Frontend Pods]
                    BE[Backend Pods]
                    DB[Database]
                    REDIS[Redis Cache]
                end

                subgraph "Platform Services"
                    KEDA[KEDA Autoscaler]
                    PROM[Prometheus]
                    GRAF[Grafana]
                end
            end
        end

        subgraph "Storage"
            EBS[EBS Volumes]
            S3[S3 Buckets]
        end
    end

    subgraph "External Services"
        USERS[End Users] --> CF[CloudFront CDN]
        CF --> ALB
        ALB --> FE
        FE --> BE
        BE --> DB
        BE --> REDIS
    end
```

## Deployment Flow

### 1. Development to Production Pipeline

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant GH as GitHub
    participant CI as GitHub Actions
    participant SQ as SonarQube
    participant SEC as Security Scanners
    participant ECR as Amazon ECR
    participant ARGO as ArgoCD
    participant K8S as EKS Cluster
    participant MON as Monitoring

    Dev->>GH: Push Code
    GH->>CI: Trigger Pipeline

    par Code Quality
        CI->>SQ: Code Analysis
        SQ-->>CI: Quality Report
    and Security Scan
        CI->>SEC: Vulnerability Scan
        SEC-->>CI: Security Report
    and Unit Tests
        CI->>CI: Run Tests
    end

    CI->>CI: Build Container
    CI->>SEC: Container Scan
    SEC-->>CI: Scan Results

    alt All Checks Pass
        CI->>ECR: Push Image
        CI->>GH: Update Manifests
        GH->>ARGO: Detect Changes
        ARGO->>K8S: Deploy Application
        K8S->>MON: Send Metrics
        CI->>Dev: Success Notification
    else Checks Fail
        CI->>Dev: Failure Notification
        CI->>CI: Block Deployment
    end
```

### 2. GitOps Synchronization

```yaml
Application Sync Process:
1. ArgoCD polls GitHub repository every 3 minutes
2. Detects changes in manifests
3. Compares desired state vs actual state
4. Auto-syncs if enabled (with auto-prune)
5. Performs health checks
6. Rollback on failure
```

## Technology Stack

### Infrastructure Layer
| Component | Technology | Purpose |
|-----------|-----------|---------|
| Cloud Provider | AWS | Infrastructure hosting |
| Container Orchestration | EKS 1.31 | Kubernetes management |
| Infrastructure as Code | Terraform 1.5+ | Infrastructure provisioning |
| Node OS | Bottlerocket | Security-focused container OS |
| Cluster Autoscaler | Karpenter | Intelligent node scaling |
| Ingress Controller | AWS Load Balancer Controller | Traffic management |
| Storage | EBS CSI Driver | Persistent volumes |

### Application Layer
| Component | Technology | Purpose |
|-----------|-----------|---------|
| Frontend | React 18 + TypeScript | User interface |
| Backend | Python FastAPI | REST API |
| Database | PostgreSQL 15 | Primary datastore |
| Cache | Redis 7 | Performance optimization |
| Message Queue | Redis Streams | Async processing |

### DevOps & Security
| Component | Technology | Purpose |
|-----------|-----------|---------|
| CI/CD | GitHub Actions | Automation pipeline |
| GitOps | ArgoCD | Declarative deployments |
| Code Quality | SonarQube | Static analysis |
| Container Scanning | Trivy, Snyk | Vulnerability detection |
| IaC Scanning | Checkov, Terrascan | Infrastructure security |
| Secrets Management | AWS Secrets Manager | Secure credential storage |
| Policy Engine | OPA | Policy enforcement |

### Observability Stack
| Component | Technology | Purpose |
|-----------|-----------|---------|
| Metrics | Prometheus | Metrics collection |
| Visualization | Grafana | Dashboards |
| Logging | CloudWatch | Centralized logging |
| Tracing | AWS X-Ray | Distributed tracing |
| APM | New Relic / Datadog | Application monitoring |

## Infrastructure Components

### Networking Architecture

```yaml
VPC Configuration:
  CIDR: 10.0.0.0/16
  Availability Zones: 3

  Subnets:
    Public:
      - 10.0.0.0/20 (AZ-1)
      - 10.0.16.0/20 (AZ-2)
      - 10.0.32.0/20 (AZ-3)
    Private:
      - 10.0.128.0/20 (AZ-1)
      - 10.0.144.0/20 (AZ-2)
      - 10.0.160.0/20 (AZ-3)

  Components:
    - Internet Gateway: Public internet access
    - NAT Gateways: Outbound internet for private subnets
    - VPC Endpoints: Private AWS service access
    - Security Groups: Network-level security
```

### EKS Cluster Configuration

```yaml
Cluster:
  Version: 1.31
  Endpoint: Public and Private
  Encryption: KMS-managed
  Logging: All control plane logs enabled

Node Groups:
  Default:
    Instance Types: [t3.large, t3.xlarge]
    Capacity Type: SPOT
    Min: 2
    Max: 10
    Desired: 3
    OS: Bottlerocket

Karpenter:
  Provisioners:
    - Spot Instances (80%)
    - On-Demand Instances (20%)
  Instance Types:
    - t3.medium to t3.2xlarge
    - c5.large to c5.4xlarge
    - m5.large to m5.4xlarge
  Interruption Handling: Enabled
  Consolidation: Enabled
```

## Application Architecture

### 3-Tier Architecture

```
┌─────────────────────────────────────────────────────┐
│                   Frontend (React)                   │
│  - Material-UI Components                            │
│  - Redux State Management                            │
│  - React Query for API calls                         │
└─────────────────────────────────────────────────────┘
                          ↕
┌─────────────────────────────────────────────────────┐
│                 Backend (FastAPI)                    │
│  - RESTful API                                       │
│  - Async Request Handling                            │
│  - JWT Authentication                                │
│  - Redis Caching                                     │
└─────────────────────────────────────────────────────┘
                          ↕
┌─────────────────────────────────────────────────────┐
│                Database (PostgreSQL)                 │
│  - Primary Data Store                                │
│  - Read Replicas                                     │
│  - Automated Backups                                 │
└─────────────────────────────────────────────────────┘
```

### Scaling Strategy

```yaml
Horizontal Pod Autoscaling:
  Backend:
    Min Replicas: 2
    Max Replicas: 20
    Metrics:
      - CPU: 70%
      - Memory: 80%
      - RPS: 100

  Frontend:
    Min Replicas: 2
    Max Replicas: 10
    Metrics:
      - CPU: 80%
      - Memory: 85%

KEDA Scaling:
  Triggers:
    - CPU Utilization
    - Memory Utilization
    - Prometheus Metrics (custom)
    - Redis Queue Length
```

## Security Architecture

### Security Layers

1. **Network Security**
   - Private subnets for workloads
   - Security groups with least privilege
   - Network policies for pod-to-pod communication
   - WAF rules on ALB

2. **Container Security**
   - Immutable container images
   - Non-root user execution
   - Read-only root filesystem
   - Security scanning in CI/CD

3. **Kubernetes Security**
   - RBAC with least privilege
   - Pod Security Standards
   - Network Policies
   - Secrets encryption at rest

4. **Application Security**
   - OWASP Top 10 compliance
   - Input validation
   - SQL injection prevention
   - XSS protection
   - CSRF tokens

5. **Supply Chain Security**
   - Signed container images
   - SBOM generation
   - Dependency scanning
   - License compliance

## Monitoring & Observability

### Metrics Collection

```yaml
Prometheus Metrics:
  System Metrics:
    - CPU, Memory, Disk, Network

  Application Metrics:
    - Request rate, Error rate, Duration (RED)
    - Saturation metrics
    - Business metrics

  Custom Metrics:
    - Order processing time
    - Cart abandonment rate
    - API response times
```

### Alerting Rules

```yaml
Critical Alerts:
  - Node Down
  - Pod CrashLooping
  - High Error Rate (>1%)
  - API Latency >2s
  - Database Connection Failed
  - Disk Space <10%

Warning Alerts:
  - CPU Usage >80%
  - Memory Usage >85%
  - Queue Length >1000
  - Certificate Expiry <30 days
```

## Disaster Recovery

### Backup Strategy

```yaml
Backup Components:
  Database:
    - Automated snapshots every 6 hours
    - Point-in-time recovery enabled
    - Cross-region replication

  Persistent Volumes:
    - EBS snapshots daily
    - Retention: 30 days

  Configuration:
    - Git repository (source of truth)
    - Terraform state in S3 with versioning
```

### RTO/RPO Targets

| Scenario | RTO | RPO |
|----------|-----|-----|
| Application Failure | 5 minutes | 0 minutes |
| Zone Failure | 10 minutes | 0 minutes |
| Region Failure | 2 hours | 1 hour |
| Data Corruption | 4 hours | 6 hours |

### Recovery Procedures

1. **Application Recovery**
   - ArgoCD automatically syncs from Git
   - Rollback via ArgoCD history

2. **Database Recovery**
   - Restore from automated backup
   - Apply point-in-time recovery

3. **Infrastructure Recovery**
   - Terraform apply from state
   - Karpenter auto-provisions nodes

## Cost Optimization

### Strategies Implemented

1. **Spot Instances** - 70% cost savings on compute
2. **Karpenter** - Right-sizing and bin-packing
3. **VPC Endpoints** - Reduced data transfer costs
4. **S3 Lifecycle Policies** - Automated archival
5. **Reserved Instances** - For predictable workloads
6. **Auto-scaling** - Scale down during off-peak

### Estimated Monthly Costs

| Component | Cost |
|-----------|------|
| EKS Control Plane | $72 |
| EC2 Instances (Spot) | ~$300 |
| Load Balancers | $25 |
| EBS Volumes | $50 |
| Data Transfer | $100 |
| RDS (PostgreSQL) | $150 |
| **Total** | **~$697** |

## Conclusion

This architecture provides:
- **High Availability** - Multi-AZ deployment
- **Scalability** - Auto-scaling at multiple layers
- **Security** - Defense in depth approach
- **Observability** - Complete visibility
- **Cost Efficiency** - Optimized resource usage
- **Developer Experience** - GitOps workflow

The platform is production-ready and follows industry best practices for cloud-native applications.