# Grafana Dashboard Setup Guide

This guide explains how to hook up the SQLite database to Grafana and load the preconfigured FinOps dashboard.

## 1. Install SQLite Datasource Plugin

Grafana does not include a SQLite driver by default. You will need to install the community-maintained **SQLite Datasource** plugin:

- **Via Grafana CLI (Local Install)**:
  ```bash
  grafana-cli plugins install frser-sqlite-datasource
  ```
- **Via Docker (Automated)**:
  Our provided `docker-compose.yml` is already configured to automatically download and load the plugin on startup using the environment variable:
  `GF_INSTALL_PLUGINS=frser-sqlite-datasource`

---

## 2. Start Grafana

Run the Docker Compose environment to spin up Grafana automatically:
```bash
docker compose up -d
```
Grafana will be accessible at: [http://localhost:3000](http://localhost:3000)
- **Username**: `admin`
- **Password**: `admin` (you will be prompted to change this on first login)

---

## 3. Configure the SQLite Datasource

Once logged into Grafana:
1. Navigate to **Connections** > **Data Sources** > **Add data source**.
2. Search for **SQLite** and select it.
3. Configure the settings:
   - **Name**: `sqlite-finops` (Important: keep this exact name so the exported dashboard matches!)
   - **Path**: `/var/lib/sqlite/finops.db` (This is where the database directory is mapped inside the container by `docker-compose.yml`).
4. Click **Save & test**. You should see a green checkmark saying "Database connection OK".

---

## 4. Import the Preconfigured Dashboard

1. Navigate to **Dashboards** > **New** > **Import**.
2. Open the file [grafana_dashboard.json](file:///d:/devops/NEW_PROJECT_FILE/full project/internship-project/dashboards/grafana_dashboard.json) and copy its entire JSON content.
3. Paste it into the **Import via panel json** box in Grafana, or click **Upload JSON file** and select the file.
4. Select the SQLite data source (`sqlite-finops`) we just created.
5. Click **Import**.

You should now see the visual panels showing your simulated/live AWS Cost & Usage metrics, daily cost trends, S3/EC2 limits, and triggered alerts!
