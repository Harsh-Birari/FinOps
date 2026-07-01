import csv
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any
from app.database import DatabaseManager

logger = logging.getLogger("finops")

class ReportGenerator:
    """Generates weekly Markdown and CSV reports based on SQLite records."""
    
    def __init__(self, db: DatabaseManager, reports_dir: Path):
        self.db = db
        self.reports_dir = reports_dir
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    def generate_reports(self) -> Dict[str, Any]:
        """Generates both Markdown and CSV reports, then stores log in DB."""
        logger.info("Starting report generation process...")
        report_date = datetime.now().strftime("%Y-%m-%d")
        
        # Gather data from DB
        daily_costs = self.db.get_daily_costs(limit=7)
        service_costs = self.db.get_cost_summary_by_service()
        latest_usage = self.db.get_latest_usage()
        active_alerts = self.db.get_active_alerts()
        estimated_bill = self.db.get_monthly_total_cost()
        
        # Define file paths
        md_file_name = f"weekly_report_{report_date}.md"
        csv_file_name = f"weekly_report_{report_date}.csv"
        
        md_path = self.reports_dir / md_file_name
        csv_path = self.reports_dir / csv_file_name
        
        # Also maintain a symlink-like static file copy requested in specs
        static_md_path = self.reports_dir / "weekly_report.md"
        static_csv_path = self.reports_dir / "sample_report.csv"
        
        # 1. Generate Markdown
        self._write_markdown_report(
            md_path=md_path,
            report_date=report_date,
            daily_costs=daily_costs,
            service_costs=service_costs,
            latest_usage=latest_usage,
            active_alerts=active_alerts,
            estimated_bill=estimated_bill
        )
        
        # Copy to static target
        with open(md_path, 'r', encoding='utf-8') as src, open(static_md_path, 'w', encoding='utf-8') as dst:
            dst.write(src.read())

        # 2. Generate CSV
        self._write_csv_report(
            csv_path=csv_path,
            latest_usage=latest_usage,
            service_costs=service_costs
        )
        
        # Copy to static target
        with open(csv_path, 'r', encoding='utf-8') as src, open(static_csv_path, 'w', newline='', encoding='utf-8') as dst:
            dst.write(src.read())
            
        # 3. Log to DB
        report_registry = {
            "report_date": report_date,
            "markdown_path": str(md_path),
            "csv_path": str(csv_path),
            "estimated_bill": estimated_bill
        }
        self.db.save_weekly_report(report_registry)
        
        logger.info(f"Report files generated successfully at: {self.reports_dir}")
        return report_registry

    def _write_markdown_report(
        self, md_path: Path, report_date: str,
        daily_costs: List[Dict[str, Any]], service_costs: List[Dict[str, Any]],
        latest_usage: List[Dict[str, Any]], active_alerts: List[Dict[str, Any]],
        estimated_bill: float
    ) -> None:
        """Writes the Markdown file with tables, trends, and recommendation logic."""
        
        # Determine overall Risk Level
        risk_level = "HEALTHY"
        critical_alerts = [a for a in active_alerts if a['severity'] == 'CRITICAL']
        warning_alerts = [a for a in active_alerts if a['severity'] == 'WARNING']
        
        if critical_alerts:
            risk_level = "CRITICAL RISK"
        elif warning_alerts or estimated_bill > 0.0:
            risk_level = "WARNING (BUDGET OVERRUN)"
            
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(f"# AWS Free Tier Usage & Cost Report ({report_date})\n\n")
            
            # Overview block
            f.write("## Executive Summary\n\n")
            f.write(f"- **Report Date**: `{report_date}`\n")
            f.write(f"- **Total Current Month cost**: `${estimated_bill:.2f} USD`\n")
            f.write(f"- **Status / Risk Level**: **{risk_level}**\n")
            f.write(f"- **Active Alerts**: `{len(active_alerts)}` (Critical: {len(critical_alerts)}, Warning: {len(warning_alerts)})\n\n")
            
            # Alerts Section
            f.write("## Active Billing & Usage Alerts\n\n")
            if not active_alerts:
                f.write("> [!NOTE]\n")
                f.write("> All resources are operating within normal limits. No active alerts.\n\n")
            else:
                f.write("| Severity | Service | Message | Triggered Value | Timestamp |\n")
                f.write("| :--- | :--- | :--- | :--- | :--- |\n")
                for a in active_alerts:
                    emoji = "🔴" if a['severity'] == "CRITICAL" else "🟡"
                    f.write(f"| {emoji} {a['severity']} | {a['service']} | {a['message']} | {a['actual_value']:.2f} | {a['timestamp']} |\n")
                f.write("\n")

            # Estimated Cost Breakdown
            f.write("## Estimated Monthly Cost by Service\n\n")
            if not service_costs:
                f.write("No cost history records found.\n\n")
            else:
                f.write("| Service | Total Monthly Cost | Currency |\n")
                f.write("| :--- | :--- | :--- |\n")
                for sc in service_costs:
                    f.write(f"| {sc['service']} | ${sc['total_cost']:.4f} | {sc['currency']} |\n")
                f.write(f"| **Total** | **${estimated_bill:.2f}** | **USD** |\n\n")

            # Usage Details
            f.write("## Free Tier Usage & Limit Tracking\n\n")
            if not latest_usage:
                f.write("No usage history records found.\n\n")
            else:
                f.write("| Service | Usage Type | Current Usage | Limit | Unit | Usage % | Status |\n")
                f.write("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n")
                for u in latest_usage:
                    pct = u['usage_percentage']
                    status = "🟢 Safe"
                    if pct >= 90:
                        status = "🔴 Critical"
                    elif pct >= 70:
                        status = "🟡 Warning"
                        
                    f.write(f"| {u['service']} | {u['usage_type']} | {u['usage_amount']:.2f} | {u['limit_amount']:.2f} | {u['usage_unit']} | {pct:.1f}% | {status} |\n")
                f.write("\n")

            # Daily cost trend
            f.write("## Daily Cost Trend (Last 7 Days)\n\n")
            if not daily_costs:
                f.write("No daily cost history available.\n\n")
            else:
                f.write("| Date | Daily Cost (USD) | Currency |\n")
                f.write("| :--- | :--- | :--- |\n")
                for dc in reversed(daily_costs):
                    f.write(f"| {dc['date']} | ${dc['cost']:.4f} | {dc['currency']} |\n")
                f.write("\n")

            # Recommendations
            f.write("## FinOps Recommendations & Action Plan\n\n")
            recs = self._generate_recommendations(latest_usage, estimated_bill)
            for idx, rec in enumerate(recs, 1):
                f.write(f"{idx}. {rec}\n")
            if not recs:
                f.write("✅ **No action required.** All systems are performing optimally within Free Tier limits.\n")
            f.write("\n")

    def _write_csv_report(self, csv_path: Path, latest_usage: List[Dict[str, Any]], service_costs: List[Dict[str, Any]]) -> None:
        """Writes structural metrics to a CSV file."""
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            
            # Cost Summary
            writer.writerow(["### SERVICE COST SUMMARY ###"])
            writer.writerow(["Service", "Cost", "Currency"])
            for sc in service_costs:
                writer.writerow([sc['service'], f"{sc['total_cost']:.4f}", sc['currency']])
            writer.writerow([])
            
            # Usage summary
            writer.writerow(["### FREE TIER USAGE SUMMARY ###"])
            writer.writerow(["Service", "Usage Type", "Usage Amount", "Limit", "Unit", "Usage Percentage"])
            for u in latest_usage:
                writer.writerow([
                    u['service'], u['usage_type'], f"{u['usage_amount']:.4f}", 
                    f"{u['limit_amount']:.2f}", u['usage_unit'], f"{u['usage_percentage']:.2f}%"
                ])

    def _generate_recommendations(self, latest_usage: List[Dict[str, Any]], estimated_bill: float) -> List[str]:
        """Generates dynamic recommendation recommendations based on actual usage metrics."""
        recs = []
        
        if estimated_bill > 0.0:
            recs.append(
                "**Investigate Cost Overruns**: Your monthly bill is estimated at **$" + f"{estimated_bill:.2f}" + 
                "**. Look into billing charges via Cost Explorer to locate non-Free Tier resources."
            )
            
        for u in latest_usage:
            service = u['service']
            pct = u['usage_percentage']
            
            if service == "EC2" and pct >= 70:
                recs.append(
                    f"**EC2 Compute Hours ({pct:.1f}%)**: Stop unused t2.micro/t3.micro instances when not in use "
                    f"(e.g., overnight/weekends). Consider writing an AWS Instance Scheduler rule to automate shutdowns."
                )
            elif service == "S3" and pct >= 80:
                recs.append(
                    f"**S3 Storage Usage ({pct:.1f}%)**: Create an S3 Lifecycle Configuration rule to transition "
                    f"older assets to Glacier, clean up incomplete multipart uploads, or delete version histories."
                )
            elif service == "EBS" and pct >= 80:
                recs.append(
                    f"**EBS Storage Volume ({pct:.1f}%)**: Terminate unattached EBS volumes and purge outdated "
                    f"EBS snapshots. Standard gp2/gp3 volumes charge standard rates past 30 GB."
                )
            elif service == "Lambda" and pct >= 80:
                recs.append(
                    f"**Lambda Request Spike ({pct:.1f}%)**: Review execution metrics in CloudWatch Logs. "
                    f"Optimize function logic, implement SQS batching, or cache response outputs."
                )
            elif service == "CloudWatch" and pct >= 75:
                recs.append(
                    f"**CloudWatch Logs Ingestion ({pct:.1f}%)**: Set short log retention policies (e.g., 7 or 14 days) "
                    f"on CloudWatch log groups and reduce excessive logging verbosity (e.g. from DEBUG to INFO)."
                )
            elif service == "RDS" and pct >= 70:
                recs.append(
                    f"**RDS Database Hours ({pct:.1f}%)**: Terminate inactive databases, stop staging db instances "
                    f"outside business hours, and review backups. Free Tier covers only single-AZ micro databases."
                )
            elif service == "DataTransfer" and pct >= 80:
                recs.append(
                    f"**AWS Data Transfer Out ({pct:.1f}%)**: Reduce internet outbound transfer. Consider caching "
                    f"outbound traffic through CloudFront (which provides extra free outbound transfer) or optimization."
                )
                
        return recs
