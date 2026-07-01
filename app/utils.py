import json
import csv
import sys
import logging
from pathlib import Path
from typing import List, Dict, Any
from tabulate import tabulate
from colorama import init, Fore, Style

# Initialize colorama
init(autoreset=True)

logger = logging.getLogger("finops")

def generate_ascii_bar(percentage: float, width: int = 20) -> str:
    """Generates an ASCII progress bar representing usage percentage."""
    filled_len = int(round(width * min(percentage, 100.0) / 100.0))
    bar = "█" * filled_len + "░" * (width - filled_len)
    
    # Apply color based on usage percent
    if percentage >= 90.0:
        color = Fore.RED
    elif percentage >= 70.0:
        color = Fore.YELLOW
    else:
        color = Fore.GREEN
        
    return f"{color}[{bar}] {percentage:.1f}%{Style.RESET_ALL}"


def render_cli_dashboard(db_manager: Any) -> None:
    """Prints a beautiful, colorized ASCII dashboard of current AWS usage and costs."""
    # Ensure stdout supports UTF-8 on Windows shell environments
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    print("\n" + "=" * 80)
    print(f"{Fore.CYAN}{Style.BRIGHT}        FINOPS DASHBOARD FOR AWS FREE TIER COST & USAGE VISIBILITY{Style.RESET_ALL}")
    print("=" * 80)
    
    # 1. Total Estimated Bill & Risk
    total_cost = db_manager.get_monthly_total_cost()
    active_alerts = db_manager.get_active_alerts()
    
    risk_level = f"{Fore.GREEN}HEALTHY"
    if any(a['severity'] == 'CRITICAL' for a in active_alerts):
        risk_level = f"{Fore.RED}{Style.BRIGHT}CRITICAL RISK"
    elif any(a['severity'] == 'WARNING' for a in active_alerts) or total_cost > 0.0:
        risk_level = f"{Fore.YELLOW}WARNING (BUDGET OVERRUN)"
        
    print(f"\n{Style.BRIGHT}Monthly Bill Estimate:{Style.RESET_ALL} ${total_cost:.2f} USD")
    print(f"{Style.BRIGHT}System Risk Status:    {Style.RESET_ALL}{risk_level}")
    print(f"{Style.BRIGHT}Active Alert Warnings: {Style.RESET_ALL}{len(active_alerts)} alerts active")
    
    # 2. Service Cost breakdown
    print(f"\n{Fore.MAGENTA}{Style.BRIGHT}--- Cost breakdown by AWS Service ---{Style.RESET_ALL}")
    costs = db_manager.get_cost_summary_by_service()
    if not costs:
        print("No cost records found.")
    else:
        headers = ["Service", "Cost (USD)", "Currency"]
        rows = [[c['service'], f"${c['total_cost']:.4f}", c['currency']] for c in costs]
        print(tabulate(rows, headers=headers, tablefmt="grid"))

    # 3. Usage & Free Tier limits
    print(f"\n{Fore.MAGENTA}{Style.BRIGHT}--- Free Tier Usage Metrics & Limits ---{Style.RESET_ALL}")
    usage = db_manager.get_latest_usage()
    if not usage:
        print("No usage records found.")
    else:
        headers = ["Service", "Usage Type", "Usage", "Limit", "Unit", "Usage Progress Bar"]
        rows = []
        for u in usage:
            progress_bar = generate_ascii_bar(u['usage_percentage'])
            rows.append([
                u['service'],
                u['usage_type'],
                f"{u['usage_amount']:.2f}",
                f"{u['limit_amount']:.2f}",
                u['usage_unit'],
                progress_bar
            ])
        print(tabulate(rows, headers=headers, tablefmt="grid"))

    # 4. Alerts
    print(f"\n{Fore.MAGENTA}{Style.BRIGHT}--- Latest Triggered Alerts ---{Style.RESET_ALL}")
    alerts = db_manager.get_latest_alerts(limit=5)
    if not alerts:
        print(f"{Fore.GREEN}No active or recent alerts found.{Style.RESET_ALL}")
    else:
        headers = ["Severity", "Service", "Alert Message", "Timestamp", "Status"]
        rows = []
        for a in alerts:
            sev_color = Fore.RED if a['severity'] == "CRITICAL" else Fore.YELLOW
            status_color = Fore.RED if a['status'] == "ACTIVE" else Fore.GREEN
            rows.append([
                f"{sev_color}{a['severity']}{Style.RESET_ALL}",
                a['service'],
                a['message'],
                a['timestamp'],
                f"{status_color}{a['status']}{Style.RESET_ALL}"
            ])
        print(tabulate(rows, headers=headers, tablefmt="grid"))
        
    print("\n" + "=" * 80 + "\n")


def export_to_csv(data: List[Dict[str, Any]], file_path: Path) -> None:
    """Exports a list of dictionaries to a CSV file."""
    if not data:
        logger.warning("No data to export to CSV.")
        return
        
    file_path.parent.mkdir(parents=True, exist_ok=True)
    keys = data[0].keys()
    
    with open(file_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(data)
        
    logger.info(f"Successfully exported data to CSV at: {file_path}")


def export_to_json(data: List[Dict[str, Any]], file_path: Path) -> None:
    """Exports data to a JSON file."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
        
    logger.info(f"Successfully exported data to JSON at: {file_path}")


def run_system_health_check(db_manager: Any, is_mock: bool) -> Dict[str, Any]:
    """Runs a health assessment of local resources, environment keys, and SQLite schema."""
    logger.info("Executing system health check...")
    
    health = {
        "status": "HEALTHY",
        "checks": {
            "database_connection": "OK",
            "database_tables": "OK",
            "thresholds_file": "OK",
            "aws_credentials_mode": "MOCK" if is_mock else "AWS LIVE",
            "log_directory": "OK",
            "report_directory": "OK"
        }
    }
    
    # 1. DB connection check
    try:
        db_manager.get_daily_costs(limit=1)
    except Exception as e:
        health["checks"]["database_connection"] = f"FAILED: {e}"
        health["status"] = "UNHEALTHY"

    # 2. Check if tables are present by running basic count queries
    try:
        with db_manager._get_connection() as conn:
            cursor = conn.cursor()
            for t in ['daily_cost', 'service_cost', 'usage_history', 'alerts', 'weekly_reports']:
                cursor.execute(f"SELECT COUNT(*) FROM {t}")
                cursor.fetchone()
    except Exception as e:
        health["checks"]["database_tables"] = f"FAILED: {e}"
        health["status"] = "UNHEALTHY"

    # 3. Check thresholds access
    from config import settings
    if not settings.THRESHOLDS_PATH.exists():
        health["checks"]["thresholds_file"] = f"FAILED: file not found at {settings.THRESHOLDS_PATH}"
        health["status"] = "UNHEALTHY"
    else:
        try:
            with open(settings.THRESHOLDS_PATH, "r") as f:
                json.load(f)
        except Exception as e:
            health["checks"]["thresholds_file"] = f"FAILED parsing thresholds JSON: {e}"
            health["status"] = "UNHEALTHY"

    # 4. Check directories writable
    if not settings.LOG_DIR.exists():
        health["checks"]["log_directory"] = "WARNING: folder does not exist"
    elif not hasattr(settings.LOG_FILE, 'open') or not settings.LOG_DIR.is_dir():
        health["checks"]["log_directory"] = "FAILED: directory issues"
        health["status"] = "UNHEALTHY"

    if not settings.REPORTS_DIR.exists():
        health["checks"]["report_directory"] = "WARNING: folder does not exist"
        
    return health
