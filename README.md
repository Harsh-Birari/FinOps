# FinOps Dashboard for Cloud Cost Visibility (Free Tier Usage Tracker)

A production-quality FinOps application designed to monitor, track, and alert on AWS Free Tier service usage and monthly billing estimates before charges occur.

## Key Features

- **AWS Billing & Cost Explorer Client**: Fully integrated Cost Explorer ingestion query flow. Includes automatic retries, backoffs, and jitter handling.
- **High-Fidelity Mock Seeding**: Seed a complete 30-day billing history containing warning levels, database transactions, and alert logs to try the app instantly.
- **Dynamic State-based Alert Evaluator**: Alerts transition through `ACTIVE` and `RESOLVED` states in the database, resolving automatically once resources are deleted or drop under limits.
- **Interactive local Visualizations**: Includes a local terminal CLI dashboard with ASCII graphs, and a complete Docker-Compose stack containing a preloaded Grafana panels dashboard.
- **Downstream Reporting**: Automatically writes Markdown summaries and CSV dataset exports for financial review.

---

## System Architecture Diagram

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

## Project Folder Structure

```
finops-dashboard/
│
├── app/
│   ├── __init__.py
│   ├── aws_client.py       # Retry-wrapped boto3 initialization for CE & CW; Mock client support
│   ├── cost_fetcher.py     # Class CostFetcher to query CE daily & service-wise cost & forecast
│   ├── usage_fetcher.py    # Class UsageFetcher to query CE & CW for usage metrics (EC2, S3, Lambda, etc.)
│   ├── parser.py           # Parsing utilities to format CE responses into clean pandas DataFrames/dicts
│   ├── database.py         # SQLite Database manager (table initialization, CRUD operations)
│   ├── alerts.py           # AlertEvaluator checking limits and writing warnings/critical to DB
│   ├── report.py           # ReportGenerator writing weekly Markdown and CSV reports
│   ├── scheduler.py        # schedule-based daemon that fetches data daily
│   └── utils.py            # CLI visual helpers (color, progress bars, tables, health check, export)
│
├── config/
│   ├── settings.py         # App configurations (DB path, regions, mock toggles, mappings)
│   └── thresholds.json     # Declarative Free Tier thresholds and alert parameters
│
├── dashboards/
│   ├── grafana_dashboard.json # Exported Grafana dashboard JSON
│   └── dashboard_setup.md  # Detailed instructions for SQLite data source connection in Grafana
│
├── database/               # Local directory holding SQLite database file
│   └── finops.db           # Generated SQLite database
│
├── reports/                # Local directory holding generated Markdown and CSV reports
│   ├── weekly_report.md
│   └── sample_report.csv
│
├── screenshots/            # UI screenshots directory
│
├── docs/
│   ├── architecture.md     # Architecture specifications
│   ├── setup.md            # Advanced setup guide
│   ├── alert_logic.md      # Detailed alert ranges and lifecycle states
│   └── api_workflow.md     # Cost Explorer API parameter descriptions
│
├── tests/
│   ├── __init__.py
│   └── test_app.py         # Test cases for database, parser, and alerts
│
├── main.py                 # Core CLI application orchestrator
├── requirements.txt        # Third-party python libraries
├── Dockerfile              # Docker image definition
├── docker-compose.yml      # Docker compose definition (Python fetcher + Grafana stack)
├── .env.example            # Environment variables configuration template
├── .gitignore              # Git ignore rules
└── README.md               # Main documentation
```

---

## Installation & Getting Started

### 1. Set Up Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
To run in **Mock Mode**, leave the AWS keys blank. To connect to **Live AWS Billing**, add your keys:
```ini
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_REGION=us-east-1
AWS_MOCK_MODE=False
```

### 2. Create Virtual Environment & Install Dependencies
```bash
# Initialize venv
python -m venv venv

# Activate venv
# On Windows:
.\venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install libraries
pip install -r requirements.txt
```

### 3. Seed Database & Run Mock Dashboard
```bash
# Seed 30 days of mock cost & usage records
python main.py --mock-setup

# View visual ASCII dashboard in terminal
python main.py --cli-dashboard
```

### 4. Running the Scheduler Daemon
To start the automatic cost-fetch pipeline running in the background:
```bash
python main.py --schedule
```

---

## Run via Docker Compose

To launch the background cost fetcher and the Grafana visualization server:

```bash
docker compose up -d --build
```
Open your browser at [http://localhost:3000](http://localhost:3000) (User: `admin` / Password: `admin`). Refer to [dashboard_setup.md](file:///d:/devops/NEW_PROJECT_FILE/full project/internship-project/dashboards/dashboard_setup.md) to set up the SQLite datasource plugin and import `dashboards/grafana_dashboard.json`.

---

## SQLite Database Schema

The database houses 5 core tables:
- **`daily_cost`**: Tracks the sum of unblended expenses per day.
- **`service_cost`**: Breaks down costs by service on a daily granularity.
- **`usage_history`**: Holds usage quantities and calculates percentage utilization against Free Tier thresholds.
- **`alerts`**: Tracks warn/critical alerts. Suppresses duplicates and marks them as `RESOLVED` automatically.
- **`weekly_reports`**: Registries of weekly status reports.

---

## Future Improvements

1. **Multi-cloud cost monitoring**: Expand fetchers to query Azure Cost Management and Google Cloud Billing APIs.
2. **Slack/Discord Webhooks**: Direct warning integrations to alert engineering channels of cost limits immediately.
3. **Machine learning cost anomaly detection**: Train cost models to alert on unusual usage spikes compared to historical baselines.

---

## License

This project is licensed under the MIT License - see the LICENSE file for details.
