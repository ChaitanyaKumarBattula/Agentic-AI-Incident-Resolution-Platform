# Agentic AI Incident Resolution Platform — Multi Agent IT Infrastructure 

### Intelligent IT Infrastructure Monitoring & Recovery

**Chaitanya Kumar Battula**

Infrastructure incidents often require engineers to check monitoring signals, inspect logs, identify the root cause, consult runbooks and obtain approval before taking corrective action.

I built this platform to bring those activities together in a single supervised, multi-agent workflow. It combines machine learning, local LLM reasoning, LangGraph, MCP diagnostic tools and retrieval-augmented generation (RAG) with a FastAPI application and an interactive operations dashboard.

The demonstration models an e-commerce IT environment using controlled, simulated faults. The same incident management approach is relevant to cloud services, retail, banking, telecommunications and other infrastructure-dependent organisations.

## What the platform does

- **Manual reporting:** Register an incident, initiate an investigation and follow its progress from the dashboard.
- **Automatic detection:** Monitor simulated health readings, detect threshold breaches and initiate the incident workflow.
- **Intelligent diagnosis:** Classify faults, collect diagnostic evidence, assess root-cause hypotheses and retrieve relevant operational runbooks.
- **Human-in-the-loop recovery:** Review the proposed correction, approve or reject it, or request further evidence. Execution requires separate authorization.
- **Independent verification:** Check post-action observations and record the incident outcome, including unresolved or escalated cases.
- **Audit and reporting:** Preserve agent findings, evidence references, plan revisions, decisions and recovery results.

## Multi-agent architecture

The Supervisor coordinates ten specialist agents through shared case state. LangGraph routes the investigation according to findings and workflow conditions.

| Agent | Responsibility |
| --- | --- |
| Supervisor | Coordinate and manage the incident lifecycle |
| Monitoring | Collect health observations |
| Classification | Identify likely incident categories |
| Log Analysis | Extract diagnostic signals |
| Root Cause | Evaluate competing hypotheses |
| Retrieval | Find relevant runbooks |
| Planning | Propose a bounded corrective plan |
| Security | Validate the action against policy |
| Approval | Coordinate the human decision |
| Execution | Perform the authorized fixture correction |
| Verification | Independently check recovery |

```mermaid
flowchart TD
    A[Manual reporting] --> C[Supervisor / LangGraph]
    B[Automatic threshold detection] --> C
    C --> D[Monitoring and ML classification]
    D --> E[LLM reasoning, MCP tools and RAG]
    E --> F[Root cause and remediation plan]
    F --> G[Security validation]
    G --> H{Human decision}
    H -->|More evidence| D
    H -->|Reject| K[Audit and stop]
    H -->|Approve| I[Authorized fixture correction]
    I --> J[Independent recovery verification]
    J --> K[Incident report and audit trail]
```

## Hybrid intelligence

The model pipeline uses **350 instrumented synthetic episodes**, split into 210 training, 70 validation and 70 holdout observations. Logistic regression identifies the incident category, while Isolation Forest assesses anomalous behaviour.

Qwen2.5 1.5B runs locally through Ollama on CPU. The model assists in selecting permitted read-only diagnostic tools through MCP. The runbook knowledge base contains 20 operational reference records; PostgreSQL and pgvector provide scoped retrieval using hashed lexical vectors.

The six simulated incident scenarios are:

| Incident | Diagnostic focus |
| --- | --- |
| Connection pool exhaustion | Rejected database connections |
| CPU overload | Workload saturation and latency |
| Memory pressure | Allocation failures |
| Application service failure | Failed health checks |
| Slow database queries | Query response latency |
| Disk quota exhaustion | Storage write failures |

A healthy control scenario is included for comparison.

## Governance and data management

PostgreSQL persists incident cases, evidence references, approval grants, action records and audit events. SQLAlchemy, psycopg and Alembic support the database layer. A bounded corrective plan, its hash and an explicit human decision determine whether an isolated fixture may be reset. The execution ledger prevents blind retries of interrupted corrective actions.

The cloud profile adds Redis-backed sessions, credential checking and coordination. One active incident worker retains the original PostgreSQL advisory-lock guarantee; the two EKS nodes provide rescheduling capacity. Interrupted fixture cases are escalated and stale grants revoked on restart.

## AWS cloud engineering

The Terraform package defines a private, two-Availability-Zone architecture in Mumbai (`ap-south-1`).

| Service | Deployment design |
| --- | --- |
| VPC, NAT and ALB | Public, private and isolated subnets; two NAT gateways; controlled application ingress |
| EKS and EC2 | Two private CPU worker nodes hosting the application and Ollama |
| RDS PostgreSQL + pgvector | Encrypted Multi-AZ incident ledger and runbook retrieval |
| ElastiCache Redis | Authenticated, encrypted session and coordination service |
| SageMaker | CPU inference endpoint serving both actual trained models |
| S3 and ECR | Encrypted model artifacts and immutable container images |
| IAM, KMS, Secrets Manager | Scoped identities, encryption and generated credentials |
| CloudWatch | Infrastructure monitoring, logs and alarms |

The cloud package contains nine root Terraform files and twelve service modules. A Windows deployment runner supports plan review, confirmed provisioning, artifact publication, database bootstrap and workload smoke checks.

Prometheus instruments API latency, LLM/ML inference, MCP tool activity, agent findings and recovery outcomes. Grafana provides a private operational dashboard. GitHub Actions workflows define regression checks, Terraform validation, container builds and an authenticated release to ECR.

## Engineering evidence

| Recorded result | Value |
| --- | ---: |
| Supplied classifier holdout accuracy | 100% |
| Supplied classifier holdout macro F1 | 1.00 |
| Anomaly detection on fault observations | 60 / 60 |
| Normal false alarms | 1 / 10 |
| Fault cases resolved in local LLM fixture verification | 6 / 6 |
| Historical regression tests | 97 passed, 5 skipped |
| Offline cloud package tests | 10 passed |

All model and incident results above come from synthetic fixtures. The cloud tests also reproduced the original model predictions across all 350 supplied observations. Reports, notebooks and model manifests are included for reproducibility.

## Run the project locally

Install Python 3.12, Docker Desktop and Ollama. Run the following commands from the project root in Windows CMD:

```cmd
Project_SETUP.cmd
Project_RUN.cmd
```

The setup runner installs dependencies, provisions the dedicated local PostgreSQL database, applies migrations and seeds the runbooks. It checks the supplied models and configures the required local services.

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Use the demonstration identity defined in `demo_login.json` for the local laboratory.

Try **Manual Reporting → CPU overload → Register → Investigate**, then review the evidence and proposed correction before approval and execution. Alternatively, use Automatic Detection to observe the continuous simulated monitoring workflow.

For AWS provisioning and monitoring, follow [CLOUD_ENGINEERING_TERRAFORM/README.md](CLOUD_ENGINEERING_TERRAFORM/README.md). Provisioned AWS resources incur charges.

## Repository structure

```text
AGENTIC_AI/
├── src/             Agent orchestration, API, ML and persistence
├── dashboard/       Interactive web application
├── knowledge_base/  Operational runbooks
├── datasets/        Synthetic incident features and labels
├── models/          Supplied models and manifests
├── lab/             Isolated infrastructure workloads
├── migrations/      PostgreSQL schema
├── scripts/         Training, validation and runtime utilities
├── notebooks/       Model and workflow demonstrations
├── tests/           Regression and integration tests
├── reports/         Recorded engineering evidence
├── CODES/           Windows setup and testing utilities
├── CLOUD_ENGINEERING_TERRAFORM/       Modular AWS infrastructure and cloud runtime
├── .github/         CI and container release workflows
├── Project_SETUP.cmd
└── Project_RUN.cmd
```

**Technology stack:** Python, LangGraph, MCP, RAG, Ollama, Qwen, Scikit-learn, FastAPI, PostgreSQL, pgvector, Redis, Docker, Kubernetes, AWS, SageMaker, Terraform, Prometheus, Grafana, CloudWatch and GitHub Actions.

