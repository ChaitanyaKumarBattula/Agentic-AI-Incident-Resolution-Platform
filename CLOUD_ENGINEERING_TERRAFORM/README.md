# P05 — Agentic AI AWS Deployment Engineering

This folder is a separate AWS deployment profile of the supplied Agentic AI Incident Resolution Platform. The original Windows launcher, model files, dashboard, core agents and local laboratory remain unchanged.

## Architecture

```mermaid
flowchart TB
    U[Operator IPv4 /32] --> A[Public ALB HTTPS]
    subgraph V[VPC 10.75.0.0/16, Mumbai]
      subgraph Z1[AZ 1]
        N1[NAT Gateway + EIP] --> I[Internet gateway]
        E1[Private EKS EC2 node 1] --> N1
      end
      subgraph Z2[AZ 2]
        N2[NAT Gateway + EIP] --> I
        E2[Private EKS EC2 node 2] --> N2
      end
      A --> E1
      A --> E2
      E1 -. eligible .-> W[One active FastAPI worker and Ollama sidecar]
      E2 -. eligible .-> W
      W --> DB[(Multi-AZ RDS PostgreSQL + pgvector)]
      W --> R[(Redis TLS primary and replica)]
      W --> P[Prometheus]
      P --> G[Grafana private dashboard]
    end
    W --> SM[SageMaker CPU incident classifier and anomaly detector]
    S3[Private KMS-encrypted S3 model bundle] --> SM
    ECR[Digest-pinned ECR images] --> E1
    ECR --> E2
    V --> CW[CloudWatch logs and alarms]
```

| Service | Configuration |
|---|---|
| VPC | Mumbai ap-south-1; two public, two private application and two isolated data subnets |
| NAT | Two gateways, Elastic IP per AZ |
| EC2 / EKS | Two private m6i.xlarge nodes (4 vCPU, 16 GiB, 100 GiB EBS); one node per AZ, maximum two per node group; EKS 1.35 |
| ALB | Restricted operator /32, HTTPS using customer ACM certificate; otherwise only health path is publicly accessible and application uses localhost tunnel |
| RDS | PostgreSQL 17 Multi-AZ, db.t4g.medium, 50 GiB gp3 encrypted with project KMS key, seven-day backup retention |
| Redis | TLS and AUTH, cache.t4g.small, Redis 7.1 primary and replica, automatic failover |
| SageMaker | One ml.m5.large real-time endpoint, supplied incident classification and anomaly models together |
| S3 | Private, versioned, TLS-only, KMS-encrypted runbooks and model archive |
| ECR | Immutable image tags, digest-pinned images, scan-on-push |
| IAM and secrets | EKS Pod Identity for endpoint invoke; scoped model artefacts; Systems Manager worker access; generated DB, Redis, operator and Grafana credentials |
| Observability | CloudWatch logs and RDS/ALB/Redis/SageMaker alarms; CloudWatch Observability EKS add-on; private Prometheus and Grafana services |

## Safe runtime architecture

The original PostgreSQL adapter **requires one active worker** via its database advisory lock. Two EKS nodes provide rescheduling capacity, not concurrent active incident workers. The deployment uses one replica, one Uvicorn process and Recreate strategy. Redis implements shared opaque session records, rate-limited credential checking, a bounded mutating HTTP request lease and renewable monitoring ownership. The PostgreSQL lock, original in-process lock, exact-plan grant and action ledger remain authoritative. Redis leases are not a fencing substitute. On restart, process-local fixtures cannot be resumed: the original ledger escalates interrupted work and invalidates stale approvals. No real infrastructure is mutated. The existing UI's explicit Duty Engineer approval remains restricted to fixture correction; separate operator and approver token identities are available for original approval APIs.

The cloud profile verifies the generated operator password rather than accepting arbitrary non-empty credentials. Qwen2.5 1.5B stays in a loopback Ollama sidecar. ML inference uses the actual two bundled artifacts via SageMaker, with their exact feature contract. The original runbook ingestion and Alembic migrations initialize the dedicated RDS database; separate runtime and migration roles are used. The runtime receives no administrator password. Prometheus instruments HTTP latency, SageMaker inference, local LLM reasoning, MCP tool calls, agent findings, monitoring state and recovery outcomes. Grafana provides a provisioned dashboard over the private Prometheus service; metrics retention is bounded and ephemeral for this demo.

## Deployment from Windows CMD

Prerequisites: Python 3.12, Docker Desktop in Linux container mode, AWS CLI v2, Terraform >=1.8, kubectl, and an authorised AWS CLI profile. Use a disposable sandbox account with budget alerts. The controller discovers AWS account, available AZs and compatible RDS engine version at runtime; no fake credential or resource ID is included. Set a real regional ACM certificate ARN and matching domain in terraform.tfvars for HTTPS, or leave both empty and use the encrypted Kubernetes tunnel. Configure DNS to the ALB if using HTTPS.

```cmd
cd /d D:\AGENTIC_AI\CLOUD_ENGINEERING_TERRAFORM
Deploy_AWS.cmd plan
Deploy_AWS.cmd deploy
Deploy_AWS.cmd credentials
Deploy_AWS.cmd tunnel
Deploy_AWS.cmd metrics
```

- `plan`: authenticate, preflight regional offerings, initialize, validate and save a Terraform plan without provisioning.
- `deploy`: build the original application plus cloud adapter, publish immutable images and the actual model bundle, require APPLY before foundation provisioning and ENDPOINTS before model hosting, bootstrap the database, deploy Kubernetes workloads and smoke-test readiness, operator identity and real endpoint invocation.
- `credentials`: print privately generated operator and approver credentials and Grafana administrator password. Keep them private.
- `tunnel`: open http://127.0.0.1:18000.
- `metrics`: open http://127.0.0.1:13000; use Grafana admin and the generated password.

```cmd
Deploy_AWS.cmd destroy
```

The destroy action requires explicit confirmations, deletes demo resources and data, and schedules the KMS key for deletion. Preserve needed evidence before cleanup. NAT, EKS, EC2, RDS, Redis, SageMaker, monitoring and storage incur AWS costs. Keep local state, runtime variables, plans and access details private; team deployments should use a separately bootstrapped encrypted remote state backend with state locking.

## CI and validation

The repository's GitHub Actions workflow runs original regression tests, cloud package unit checks, Terraform init/validate and container builds. Cloud provisioning remains a reviewed operator action. See VALIDATION_REPORT.md for the exact local validation boundary.

For GitHub container delivery, set the exact repository and existing account OIDC provider ARN in Terraform variables. The optional role trusts only that repository's `aws-release` GitHub environment. Configure environment approval and the repository/environment variables `AWS_RELEASE_ROLE_ARN`, `AWS_REGION`, and `ECR_REPOSITORY` using Terraform outputs. The manually dispatched release workflow publishes immutable application and inference containers to ECR using short-lived credentials. It intentionally cannot modify the cluster, incidents or Terraform state.

