# FinOps Dashboard Architecture Documentation

This document outlines the software design, execution flow, database relations, and components of the Free Tier Cost Visibility System.

## Architecture Block Diagram

The following Mermaid diagram visualizes the data flow from AWS (or Mock client) down to SQLite, reports, CLI, and Grafana:

```mermaid
graph TD
    subgraph Cloud [AWS Cloud Resources]
        CE[Cost Explorer API]
        CW[CloudWatch API]
    end

    subgraph MockEngine [Simulation Mode]
        MCE[Mock CE Client]
    end

    subgraph AppCore [Python Core Client]
        ACM[AWS Client Manager]
        CF[Cost Fetcher]
        UF[Usage Fetcher]
        P[Parser]
        AE[Alert Evaluator]
        RG[Report Generator]
    end

    subgraph Storage [Persistence]
        DB[(SQLite database: finops.db)]
    end

    subgraph Output [Delivery & Visualization]
        CLI[Colorized Console Dashboard]
        RPT_MD[Markdown Report]
        RPT_CSV[CSV Datasets]
        GF[Grafana Dashboard]
    end

    %% Flow arrows
    ACM -->|Live Session| CE
    ACM -->|Credential Fallback or Force Mock| MCE
    CF -->|Fetch raw cost data| ACM
    UF -->|Fetch usage metrics| ACM
    CF --> P
    UF --> P
    P -->|Structured DataFrames/Dicts| DB
    DB -->|Read recent history| AE
    AE -->|Evaluate and write triggers| DB
    DB -->|Read statistics| RG
    RG -->|Write Markdown/CSV| RPT_MD
    RG -->|Write CSV| RPT_CSV
    DB -->|Grafana SQLite Plugin| GF
    DB -->|Tabulate CLI rendering| CLI
```

---

## Technical Component Details

### 1. Ingestion Pipeline
The entrypoint (`main.py`) controls ingestion triggers (either `--run-once` CLI triggers or daily ticks from `Scheduler`).
- **AWSClientManager** acts as a client provider. It tests connection using the STS credentials checks. If keys are invalid or unset, it silently launches the high-fidelity mock client `MockCEClient`.
- **Fetcher & Parser modules** map raw boto3 nested JSON responses into flat pandas lists of dicts ready to be loaded to SQL tables.

### 2. State & Persistence (SQLite)
The application leverages a local SQLite file database stored at `database/finops.db`. Table initialization and insertions are handled by `DatabaseManager`.
To ensure operations are idempotent, we use `INSERT OR REPLACE` (upserts) keying off UNIQUE indexes (`date` for daily costs, and combinations for service costs and usage limits). This allows the collector to run multiple times per day without duplicating history records.

### 3. State-based Alert Rules
The **AlertEvaluator** reads `config/thresholds.json` and evaluates the percentage of resource utilization. Alerts have active states:
- If a threshold is crossed, an alert is logged with state `ACTIVE`.
- If an alert is already active, we skip writing duplicate alerts to avoid notification spam.
- If usage falls back below thresholds on subsequent checks, the evaluator flags the alert state as `RESOLVED`.
- Estimated costs > $0.00 immediately trigger a `CRITICAL` billing alert.

### 4. Downstream Visualizations
- **CLI Dashboard**: Prints formatted fancy grids using `tabulate` and colored bars using `colorama` ANSI escapes to display current month metrics quickly.
- **Weekly Report**: Compiles MD tables and lists recommendations for resource cleanup (like terminating idle EC2 instances or S3 version cleaning).
- **Grafana Panel Grid**: Queries SQLite directly to render interactive time-series plots, pie charts, and gauges.
