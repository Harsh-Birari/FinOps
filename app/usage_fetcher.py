import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any

from app.aws_client import retry_aws_call
from app.parser import parse_usage_history

logger = logging.getLogger("finops")

class UsageFetcher:
    """Fetches AWS usage quantities for Free Tier services from Cost Explorer."""
    
    def __init__(self, ce_client: Any, thresholds: Dict[str, Any]):
        self.client = ce_client
        self.thresholds = thresholds

    @retry_aws_call(max_retries=3, base_delay=1.5)
    def fetch_usage_history(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """
        Queries AWS Cost Explorer to obtain UsageQuantity metrics grouped by service.
        Dates in format YYYY-MM-DD.
        """
        logger.info(f"Fetching AWS Usage quantities from {start_date} to {end_date}")
        
        # We query for both UnblendedCost and UsageQuantity
        response = self.client.get_cost_and_usage(
            TimePeriod={"Start": start_date, "End": end_date},
            Granularity="DAILY",
            Metrics=["UnblendedCost", "UsageQuantity"],
            GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}]
        )
        
        return parse_usage_history(response, self.thresholds)
