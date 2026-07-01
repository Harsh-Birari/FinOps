import json
import logging
from datetime import datetime
from typing import Dict, List, Any
from app.database import DatabaseManager

logger = logging.getLogger("finops")

class AlertEvaluator:
    """Evaluates cost and usage records against configured thresholds and saves alerts to DB."""
    
    def __init__(self, db: DatabaseManager, thresholds: Dict[str, Any]):
        self.db = db
        self.thresholds = thresholds

    def evaluate_all(self, latest_usage: List[Dict[str, Any]], estimated_cost: float) -> List[Dict[str, Any]]:
        """
        Evaluates current usage metrics and cost against thresholds.
        Resolves cleared alerts and inserts new active alerts.
        """
        logger.info("Evaluating alert thresholds against current metrics...")
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        triggered_alerts = []
        
        # Get currently active alerts from database to prevent duplicate active alerts
        active_alerts = self.db.get_active_alerts()
        active_services = {a['service']: a for a in active_alerts}

        # 1. Evaluate service usages
        evaluated_services = set()
        for record in latest_usage:
            service = record['service']
            usage_amount = record['usage_amount']
            usage_unit = record['usage_unit']
            usage_pct = record['usage_percentage']
            
            if service not in self.thresholds:
                continue
                
            evaluated_services.add(service)
            config = self.thresholds[service]
            warning_pct = config.get("warning_pct", 80.0)
            critical_pct = config.get("critical_pct", 95.0)
            limit = config.get("limit", 0.0)
            
            severity = None
            message = ""
            
            if usage_pct >= critical_pct:
                severity = "CRITICAL"
                message = f"{service} usage at {usage_pct:.1f}% ({usage_amount:.2f} / {limit:.2f} {usage_unit}) - Exceeded Critical Threshold ({critical_pct}%)"
            elif usage_pct >= warning_pct:
                severity = "WARNING"
                message = f"{service} usage at {usage_pct:.1f}% ({usage_amount:.2f} / {limit:.2f} {usage_unit}) - Exceeded Warning Threshold ({warning_pct}%)"

            if severity:
                # Check if this alert is already active
                existing = active_services.get(service)
                if not existing or existing['severity'] != severity:
                    # If existing exists but severity changed, resolve old one first
                    if existing:
                        self.db.update_alert_status(existing['id'], 'RESOLVED')
                        logger.info(f"Resolved previous alert for {service} due to severity change.")
                    
                    alert = {
                        "timestamp": timestamp,
                        "service": service,
                        "severity": severity,
                        "message": message,
                        "threshold_value": limit * (critical_pct if severity == "CRITICAL" else warning_pct) / 100.0,
                        "actual_value": usage_amount,
                        "status": "ACTIVE"
                    }
                    self.db.save_alert(alert)
                    triggered_alerts.append(alert)
                    logger.warning(f"ALERT TRIGGERED: [{severity}] {message}")
            else:
                # If usage is below thresholds, resolve any active alert
                if service in active_services:
                    existing = active_services[service]
                    self.db.update_alert_status(existing['id'], 'RESOLVED')
                    logger.info(f"RESOLVED: {service} usage is back within normal bounds.")

        # 2. Evaluate Monthly Estimated Cost Alert
        cost_key = "MonthlyEstimatedCost"
        if cost_key in self.thresholds:
            config = self.thresholds[cost_key]
            limit = config.get("limit", 0.0)
            
            if estimated_cost > limit:
                # Cost is above limit (which is $0.00 for free tier!)
                existing = active_services.get("CostExplorer")
                if not existing:
                    alert = {
                        "timestamp": timestamp,
                        "service": "CostExplorer",
                        "severity": "CRITICAL",
                        "message": f"Monthly Estimated Cost of ${estimated_cost:.2f} USD exceeds the Free Tier Cost Limit of ${limit:.2f} USD",
                        "threshold_value": limit,
                        "actual_value": estimated_cost,
                        "status": "ACTIVE"
                    }
                    self.db.save_alert(alert)
                    triggered_alerts.append(alert)
                    logger.warning(f"ALERT TRIGGERED: [CRITICAL] {alert['message']}")
            else:
                if "CostExplorer" in active_services:
                    existing = active_services["CostExplorer"]
                    self.db.update_alert_status(existing['id'], 'RESOLVED')
                    logger.info("RESOLVED: Cost is back to $0.00.")
                    
        return triggered_alerts
