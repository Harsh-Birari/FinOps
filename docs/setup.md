# FinOps Dashboard Setup Guide

This guide covers local environment installation, AWS credential configuration, command execution, and Docker orchestration.

## Prerequisites

- **Python**: 3.12+
- **Docker**: Engine & Compose (for Grafana integration)

---

## 1. Local Environment Setup

Clone the repository and navigate into the root directory:

```bash
# Create a Python virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

# Install required dependencies
pip install -r requirements.txt
```

---

## 2. AWS Credentials Configuration

To fetch real AWS billing data, you need to configure access keys for an IAM user with Cost Explorer privileges.

### Recommended IAM Policy
Create an IAM Policy with the following JSON schema and attach it to your IAM User or Role:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "FinOpsDashboardPermissions",
            "Effect": "Allow",
            "Action": [
                "ce:GetCostAndUsage",
                "ce:GetCostForecast",
                "sts:GetCallerIdentity"
            ],
            "Resource": "*"
        }
    ]
}
```

> [!WARNING]
> Cost Explorer is a global billing API. The requests must go to the `us-east-1` endpoint, which is handled automatically by the application code.

### Configure Environment Variables
Create a file named `.env` in the project root (using the template in `.env.example`):

```ini
AWS_ACCESS_KEY_ID=your_access_key_here
AWS_SECRET_ACCESS_KEY=your_secret_key_here
AWS_REGION=us-east-1
AWS_MOCK_MODE=False
DATABASE_PATH=database/finops.db
LOG_LEVEL=INFO
```

*Note: If `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` are left blank, the application will automatically run in Mock Mode, seeding the database with dummy metrics.*

---

## 3. Running the Application CLI

The application supports various CLI arguments. Run `python main.py --help` to view all.

### A. Run Database Seeder (Mock Setup)
Seeds the SQLite database with 30 days of realistic history, runs alerts, and creates Markdown/CSV reports. Highly recommended on first setup:
```bash
python main.py --mock-setup
```

### B. Fetch Cost Data (Run Once)
Collects billing and resource usage, writes metrics to DB, checks alerts, and updates weekly reports:
```bash
python main.py --run-once
```

### C. Show Local CLI Dashboard
Renders colorized ASCII tables and progress bars displaying current AWS Free Tier statuses in your terminal:
```bash
python main.py --cli-dashboard
```

### D. System Diagnostics
Runs connection checks, verifies folder permissions, and displays statuses:
```bash
python main.py --health-check
```

### E. Start Scheduler Daemon
Runs the data collection cycle on a daily background loop (ticks at 01:00 AM by default):
```bash
python main.py --schedule
```

---

## 4. Run via Docker Compose

To boot both the automated billing fetcher and the Grafana visualization environment simultaneously:

```bash
# Start container orchestration
docker compose up -d --build
```

This command will:
1. Compile the Python app into a lightweight container.
2. Initialize Grafana with the SQLite datasource plugin preloaded.
3. Share the SQLite database folder via a shared Docker volume.
4. Grafana will be available at [http://localhost:3000](http://localhost:3000) (User: `admin` / Pass: `admin`). Follow the [Grafana Setup Guide](file:///d:/devops/NEW_PROJECT_FILE/full project/internship-project/dashboards/dashboard_setup.md) to import the JSON dashboard!
