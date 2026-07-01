import os
import sys
import json
import argparse
import logging
from datetime import datetime, timedelta
from pathlib import Path
from tqdm import tqdm

from config import settings
from app.database import DatabaseManager
from app.aws_client import AWSClientManager
from app.cost_fetcher import CostFetcher
from app.usage_fetcher import UsageFetcher
from app.alerts import AlertEvaluator
from app.report import ReportGenerator
from app.scheduler import ServiceScheduler
from app.utils import render_cli_dashboard, run_system_health_check, export_to_csv, export_to_json

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(settings.LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("finops")

def get_thresholds() -> dict:
    """Reads configured thresholds from settings."""
    try:
        with open(settings.THRESHOLDS_PATH, "r") as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Failed to read thresholds from {settings.THRESHOLDS_PATH}: {e}")
        # Return static fallback
        return {
            "EC2": {"limit": 750.0, "unit": "Hrs", "warning_pct": 70.0, "critical_pct": 90.0},
            "S3": {"limit": 5.0, "unit": "GB", "warning_pct": 80.0, "critical_pct": 95.0},
            "Lambda": {"limit": 1000000.0, "unit": "Requests", "warning_pct": 80.0, "critical_pct": 90.0},
            "MonthlyEstimatedCost": {"limit": 0.0, "unit": "USD", "warning_pct": 0.0, "critical_pct": 0.0}
        }


def seed_mock_history(db: DatabaseManager, thresholds: dict) -> None:
    """Seeds the SQLite database with 30 days of realistic billing and resource usage history."""
    logger.info("Seeding database with 30-day realistic mock history...")
    db.clear_database()
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=30)
    
    # We will simulate data collection daily for the last 30 days
    evaluator = AlertEvaluator(db, thresholds)
    
    # Progress bar for visual feedback
    print("\nGenerating simulated 30-day history database:")
    for i in tqdm(range(31), desc="Seeding data"):
        curr_date = start_date + timedelta(days=i)
        curr_str = curr_date.strftime("%Y-%m-%d")
        
        # 1. Simulate daily cost
        # Costs gradually increase as resources expand
        base_cost = 0.0
        # If past day 15, simulate running an extra non-free instance (charging ~$0.01 per hour)
        if i >= 15:
            base_cost += (48.0 - 24.0) * 0.0116
        # S3 storage costs starting day 25
        s3_gb = 0.1 + (i * 0.16)
        if s3_gb > 5.0:
            base_cost += (s3_gb - 5.0) * 0.023
        # EBS pro-rated cost
        ebs_gb = 32.0
        if ebs_gb > 30.0:
            base_cost += (ebs_gb - 30.0) * 0.10 / 30.0
            
        daily_costs = [{"date": curr_str, "cost": base_cost, "currency": "USD"}]
        db.save_daily_costs(daily_costs)
        
        # 2. Simulate Service breakdown costs
        service_costs = []
        if i >= 15:
            service_costs.append({"date": curr_str, "service": "EC2", "cost": (48.0 - 24.0) * 0.0116, "currency": "USD"})
        else:
            service_costs.append({"date": curr_str, "service": "EC2", "cost": 0.0, "currency": "USD"})
            
        if s3_gb > 5.0:
            service_costs.append({"date": curr_str, "service": "S3", "cost": (s3_gb - 5.0) * 0.023, "currency": "USD"})
        else:
            service_costs.append({"date": curr_str, "service": "S3", "cost": 0.0, "currency": "USD"})
            
        if ebs_gb > 30.0:
            service_costs.append({"date": curr_str, "service": "EBS", "cost": (ebs_gb - 30.0) * 0.10 / 30.0, "currency": "USD"})
        else:
            service_costs.append({"date": curr_str, "service": "EBS", "cost": 0.0, "currency": "USD"})
            
        db.save_service_costs(service_costs)
        
        # 3. Simulate usage history
        usage_records = [
            # EC2 hours
            {
                "date": curr_str,
                "service": "EC2",
                "usage_type": thresholds["EC2"]["description"],
                "usage_amount": 24.0 if i < 15 else 48.0,
                "usage_unit": thresholds["EC2"]["unit"],
                "limit_amount": thresholds["EC2"]["limit"],
                "usage_percentage": ((24.0 if i < 15 else 48.0) / thresholds["EC2"]["limit"]) * 100.0
            },
            # S3 GB Standard Storage
            {
                "date": curr_str,
                "service": "S3",
                "usage_type": thresholds["S3"]["description"],
                "usage_amount": s3_gb,
                "usage_unit": thresholds["S3"]["unit"],
                "limit_amount": thresholds["S3"]["limit"],
                "usage_percentage": (s3_gb / thresholds["S3"]["limit"]) * 100.0
            },
            # Lambda request counts (spikes on weekend)
            {
                "date": curr_str,
                "service": "Lambda",
                "usage_type": thresholds["Lambda"]["description"],
                "usage_amount": 45000.0 if curr_date.weekday() >= 5 else 22000.0,
                "usage_unit": thresholds["Lambda"]["unit"],
                "limit_amount": thresholds["Lambda"]["limit"],
                "usage_percentage": ((45000.0 if curr_date.weekday() >= 5 else 22000.0) / thresholds["Lambda"]["limit"]) * 100.0
            },
            # EBS
            {
                "date": curr_str,
                "service": "EBS",
                "usage_type": thresholds["EBS"]["description"],
                "usage_amount": ebs_gb,
                "usage_unit": thresholds["EBS"]["unit"],
                "limit_amount": thresholds["EBS"]["limit"],
                "usage_percentage": (ebs_gb / thresholds["EBS"]["limit"]) * 100.0
            },
            # CloudWatch Logs
            {
                "date": curr_str,
                "service": "CloudWatch",
                "usage_type": thresholds["CloudWatch"]["description"],
                "usage_amount": 0.2 + (i * 0.35), # Accumulates to ~10.7 GB
                "usage_unit": thresholds["CloudWatch"]["unit"],
                "limit_amount": thresholds["CloudWatch"]["limit"],
                "usage_percentage": ((0.2 + (i * 0.35)) / thresholds["CloudWatch"]["limit"]) * 100.0
            },
            # RDS Single-AZ micro db hours
            {
                "date": curr_str,
                "service": "RDS",
                "usage_type": thresholds["RDS"]["description"],
                "usage_amount": 24.0,
                "usage_unit": thresholds["RDS"]["unit"],
                "limit_amount": thresholds["RDS"]["limit"],
                "usage_percentage": (24.0 / thresholds["RDS"]["limit"]) * 100.0
            },
            # DataTransfer Out (internet)
            {
                "date": curr_str,
                "service": "DataTransfer",
                "usage_type": thresholds["DataTransfer"]["description"],
                "usage_amount": 1.0 + (i * 2.8), # Accumulates to ~85 GB
                "usage_unit": thresholds["DataTransfer"]["unit"],
                "limit_amount": thresholds["DataTransfer"]["limit"],
                "usage_percentage": ((1.0 + (i * 2.8)) / thresholds["DataTransfer"]["limit"]) * 100.0
            }
        ]
        db.save_usage_history(usage_records)
        
        # 4. Trigger alert rule checks for this day
        # Calculate month-to-date cost on this day
        running_month_cost = sum(float(db.get_daily_costs(limit=i+1)[j]['cost']) for j in range(i+1)) if i > 0 else base_cost
        evaluator.evaluate_all(usage_records, running_month_cost)
        
    logger.info("Mock seeding operation completed successfully.")


def run_collection_cycle(
    db: DatabaseManager, client_manager: AWSClientManager, 
    thresholds: dict
) -> float:
    """Executes a single data collection cycle: fetches cost, usage, evaluates alerts, generates reports."""
    logger.info("Executing standard FinOps collection cycle...")
    
    # Establish fetcher clients
    ce_client = client_manager.get_ce_client()
    cost_fetcher = CostFetcher(ce_client)
    usage_fetcher = UsageFetcher(ce_client, thresholds)
    
    # Establish query windows
    end_date = datetime.now() + timedelta(days=1) # CE needs end date exclusive
    start_date = end_date - timedelta(days=7) # Fetch last 7 days daily
    
    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")
    
    # 1. Fetch costs
    print("Fetching Daily costs...")
    daily_costs = cost_fetcher.fetch_daily_costs(start_str, end_str)
    db.save_daily_costs(daily_costs)
    
    print("Fetching service breakdown costs...")
    service_costs = cost_fetcher.fetch_service_costs(start_str, end_str)
    db.save_service_costs(service_costs)
    
    # 2. Fetch resource usage quantities
    print("Fetching resource usage quantities...")
    usage_records = usage_fetcher.fetch_usage_history(start_str, end_str)
    db.save_usage_history(usage_records)
    
    # 3. Retrieve estimated bill & evaluate alert conditions
    estimated_bill = db.get_monthly_total_cost()
    
    print("Checking alert thresholds...")
    evaluator = AlertEvaluator(db, thresholds)
    evaluator.evaluate_all(usage_records, estimated_bill)
    
    # 4. Generate reports
    print("Generating status reports...")
    report_generator = ReportGenerator(db, settings.REPORTS_DIR)
    report_generator.generate_reports()
    
    logger.info("Data collection and report generation cycle successfully finished.")
    return estimated_bill


def main() -> None:
    """CLI orchestrator parsing arguments and directing program execution flows."""
    parser = argparse.ArgumentParser(
        description="FinOps Dashboard for AWS Free Tier Cost & Usage Visibility Tracker"
    )
    
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--run-once", action="store_true",
        help="Execute the cost and usage fetch cycle immediately and exit"
    )
    group.add_argument(
        "--cli-dashboard", action="store_true",
        help="Render the local ASCII console dashboard and exit"
    )
    group.add_argument(
        "--health-check", action="store_true",
        help="Run system diagnostic checks and exit"
    )
    group.add_argument(
        "--mock-setup", action="store_true",
        help="Seed SQLite database with 30 days of realistic mock data for testing"
    )
    group.add_argument(
        "--schedule", action="store_true",
        help="Start the background daily scheduler daemon"
    )
    
    parser.add_argument(
        "--export-csv", type=str, metavar="FILEPATH",
        help="Export all usage history records to the specified CSV filepath"
    )
    parser.add_argument(
        "--export-json", type=str, metavar="FILEPATH",
        help="Export all usage history records to the specified JSON filepath"
    )
    
    args = parser.parse_args()
    
    # Initialize components
    db_manager = DatabaseManager(settings.DATABASE_PATH)
    thresholds = get_thresholds()
    
    # If seeding database with mock history is requested
    if args.mock_setup:
        seed_mock_history(db_manager, thresholds)
        # Generate initial reports based on seeded data
        report_generator = ReportGenerator(db_manager, settings.REPORTS_DIR)
        report_generator.generate_reports()
        print(f"\n[OK] Database seeded and reports written to {settings.REPORTS_DIR}")
        sys.exit(0)

    # Initialize AWS connection manager (live or mock depending on env)
    client_manager = AWSClientManager()
    
    if args.health_check:
        health = run_system_health_check(db_manager, client_manager.is_mock())
        print(json.dumps(health, indent=4))
        sys.exit(0 if health["status"] == "HEALTHY" else 1)
        
    if args.export_csv:
        usage_data = db_manager.get_latest_usage()
        export_to_csv(usage_data, Path(args.export_csv))
        sys.exit(0)

    if args.export_json:
        usage_data = db_manager.get_latest_usage()
        export_to_json(usage_data, Path(args.export_json))
        sys.exit(0)
        
    if args.run_once:
        run_collection_cycle(db_manager, client_manager, thresholds)
        sys.exit(0)
        
    if args.cli_dashboard:
        # If DB is empty, run a quick collection cycle or prompt user to seed
        latest_usage = db_manager.get_latest_usage()
        if not latest_usage:
            logger.info("Database is empty. Executing initial collect cycle...")
            run_collection_cycle(db_manager, client_manager, thresholds)
        render_cli_dashboard(db_manager)
        sys.exit(0)
        
    if args.schedule:
        scheduler = ServiceScheduler()
        # Schedule the job to run daily at 01:00 AM
        # Define the job wrapper
        def job():
            try:
                run_collection_cycle(db_manager, client_manager, thresholds)
            except Exception as ex:
                logger.error(f"Daily collection job failed: {ex}")
                
        scheduler.start(job, run_time_at="01:00")
        sys.exit(0)
        
    # Default behavior if run without arguments:
    # Check if database is empty. If it is, seed it with mock history so it immediately renders
    latest_usage = db_manager.get_latest_usage()
    if not latest_usage:
        print("First-time setup detected. Seeding mock history so dashboard is interactive...")
        seed_mock_history(db_manager, thresholds)
        report_generator = ReportGenerator(db_manager, settings.REPORTS_DIR)
        report_generator.generate_reports()
        
    render_cli_dashboard(db_manager)
    print("Hint: Run with --help to see other available CLI options.")


if __name__ == "__main__":
    main()
