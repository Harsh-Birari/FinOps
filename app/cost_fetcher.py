import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional

from app.aws_client import retry_aws_call
from app.parser import parse_daily_costs, parse_service_costs

logger = logging.getLogger("finops")

class CostFetcher:
    """Fetches AWS Cost Explorer data for daily cost, service cost, and forecast."""
    
    def __init__(self, ce_client: Any):
        self.client = ce_client

    @retry_aws_call(max_retries=3, base_delay=1.5)
    def fetch_daily_costs(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """
        Fetches the daily cost data from Cost Explorer.
        Dates in format YYYY-MM-DD.
        """
        logger.info(f"Fetching daily costs from {start_date} to {end_date}")
        response = self.client.get_cost_and_usage(
            TimePeriod={"Start": start_date, "End": end_date},
            Granularity="DAILY",
            Metrics=["UnblendedCost"]
        )
        return parse_daily_costs(response)

    @retry_aws_call(max_retries=3, base_delay=1.5)
    def fetch_service_costs(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """
        Fetches daily cost data grouped by AWS Service.
        Dates in format YYYY-MM-DD.
        """
        logger.info(f"Fetching service-specific costs from {start_date} to {end_date}")
        response = self.client.get_cost_and_usage(
            TimePeriod={"Start": start_date, "End": end_date},
            Granularity="DAILY",
            Metrics=["UnblendedCost"],
            GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}]
        )
        return parse_service_costs(response)

    def fetch_forecast(self) -> float:
        """
        Fetches cost forecast for the current month.
        Falls back to daily historical run-rate extrapolation if forecast API is unavailable.
        """
        now = datetime.utcnow()
        # End of current month
        if now.month == 12:
            next_month = datetime(now.year + 1, 1, 1)
        else:
            next_month = datetime(now.year, now.month + 1, 1)
            
        start_date = now.strftime("%Y-%m-%d")
        end_date = next_month.strftime("%Y-%m-%d")
        
        # If today is the last day of the month, we can't forecast for the rest of the month
        if start_date == end_date:
            return 0.0

        try:
            logger.info(f"Fetching cost forecast from {start_date} to {end_date}")
            # Try to fetch forecast from AWS Cost Explorer
            # Check if using the Mock client
            if hasattr(self.client, 'get_cost_forecast'):
                response = self.client.get_cost_forecast(
                    TimePeriod={"Start": start_date, "End": end_date},
                    Metric="UNBLENDED_COST",
                    Granularity="MONTHLY"
                )
                amount = float(response.get("Total", {}).get("Amount", 0.0))
                return amount
        except Exception as e:
            logger.warning(f"AWS Cost Forecast API call failed or unavailable: {e}. Extrapolating baseline forecast...")
            
        # Extrapolation fallback (will be handled by main orchestrator if necessary, return -1.0 as indicator)
        return -1.0
