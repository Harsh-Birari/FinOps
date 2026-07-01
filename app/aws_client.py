import time
import logging
import random
from datetime import datetime, timedelta
from typing import Dict, List, Any, Callable
import boto3
from botocore.exceptions import ClientError, BotoCoreError

from config import settings

logger = logging.getLogger("finops")

def retry_aws_call(max_retries: int = 3, base_delay: float = 2.0) -> Callable:
    """Decorator to retry AWS client calls on rate limit or temporary network failures."""
    def decorator(func: Callable) -> Callable:
        def wrapper(*args, **kwargs):
            retries = 0
            while True:
                try:
                    return func(*args, **kwargs)
                except (ClientError, BotoCoreError) as e:
                    retries += 1
                    # Check for rate throttling/limiting errors
                    is_throttling = False
                    if isinstance(e, ClientError):
                        error_code = e.response.get('Error', {}).get('Code', '')
                        if error_code in ['RequestLimitExceeded', 'Throttling', 'ProvisionedThroughputExceededException', 'LimitExceededException']:
                            is_throttling = True
                            logger.warning(f"AWS rate limit exceeded. Retrying in background...")

                    if retries > max_retries:
                        logger.error(f"AWS API call failed after {max_retries} retries: {e}")
                        raise e
                    
                    delay = base_delay * (2 ** retries) + random.uniform(0.1, 1.0)
                    logger.info(f"Retrying AWS API call {func.__name__} in {delay:.2f}s (Attempt {retries}/{max_retries})...")
                    time.sleep(delay)
        return wrapper
    return decorator


class MockCEClient:
    """Mock boto3 Cost Explorer client returning high-fidelity data matching standard CE response schemas."""
    
    def __init__(self):
        logger.info("Initializing High-Fidelity Mock AWS Cost Explorer Client.")
        
    def get_cost_and_usage(self, **kwargs) -> Dict[str, Any]:
        """Simulates Cost Explorer responses based on group/filter args."""
        time_period = kwargs.get('TimePeriod', {})
        start_str = time_period.get('Start', '2026-06-01')
        end_str = time_period.get('End', '2026-06-30')
        metrics = kwargs.get('Metrics', ['UnblendedCost'])
        group_by = kwargs.get('GroupBy', [])
        
        start_date = datetime.strptime(start_str, "%Y-%m-%d")
        end_date = datetime.strptime(end_str, "%Y-%m-%d")
        delta = end_date - start_date
        
        results_by_time = []
        
        # If we group by SERVICE
        is_group_by_service = any(g.get('Type') == 'DIMENSION' and g.get('Key') == 'SERVICE' for g in group_by)
        # If we filter or group by USAGE_TYPE
        is_usage_quantity = 'UsageQuantity' in metrics

        for i in range(delta.days):
            current_date = start_date + timedelta(days=i)
            curr_str = current_date.strftime("%Y-%m-%d")
            next_str = (current_date + timedelta(days=1)).strftime("%Y-%m-%d")
            
            time_frame = {"Start": curr_str, "End": next_str}
            groups = []
            
            if is_group_by_service:
                # Generate cost or usage for multiple services
                # We want S3, EC2, Lambda, RDS, EBS, CloudWatch, DataTransfer, IAM
                services = [
                    ("Amazon Elastic Compute Cloud - Compute", 0.0, "Hrs", 20.0 + random.uniform(0.5, 2.0)), 
                    ("Amazon Simple Storage Service", 0.0, "GB", 0.12 + random.uniform(0.005, 0.02)), # Slowly growing storage
                    ("AWS Lambda", 0.0, "Requests", 20000 + random.randint(1000, 5000)),
                    ("Amazon Relational Database Service", 0.0, "Hrs", 24.0),
                    ("Amazon Elastic Block Store", 0.0, "GB-Mo", 1.0),
                    ("AmazonCloudWatch", 0.0, "GB", 0.25 + random.uniform(0.01, 0.05)),
                    ("AWS Data Transfer", 0.0, "GB", 2.0 + random.uniform(0.1, 0.5)),
                    ("AWS Identity and Access Management", 0.0, "Count", 5.0)
                ]
                
                # Make costs start showing up or keep them at 0 for free tier simulation
                # Let's say EC2 is free (unblended cost = 0.0) but S3 Standard storage costs slightly exceed free tier standard sizes, 
                # or EBS is slightly charged, or EC2 goes over limits slightly on some days.
                # Let's mock a cost of $0.05 on EC2 for the last 5 days to trigger estimated cost alert
                for s_name, base_cost, unit, base_usage in services:
                    cost = base_cost
                    usage = base_usage
                    
                    # EC2 run hours: 24h a day. Let's make it 24h or 48h (if 2 instances)
                    if s_name == "Amazon Elastic Compute Cloud - Compute":
                        # Simulate running two t2.micro instances on some days
                        usage = 24.0 if i < 15 else 48.0 # Total hours will exceed 750 (15*24 + 15*48 = 1080 hours)
                        cost = 0.0 if usage <= 24.0 else (usage - 24.0) * 0.0116 # Charge for the second instance!
                    elif s_name == "Amazon Simple Storage Service":
                        # Accumulate S3 size over the month
                        usage = 0.1 + (i * 0.16) # Day 30: 0.1 + 4.8 = 4.9 GB (Warning threshold is > 4.0 GB)
                        if usage > 5.0: # RDS/S3 Free limit is 5 GB
                            cost = (usage - 5.0) * 0.023 # Standard S3 storage cost rate
                        else:
                            cost = 0.0
                    elif s_name == "AWS Lambda":
                        # Spike requests on weekends
                        is_weekend = (start_date + timedelta(days=i)).weekday() >= 5
                        usage = 45000 if is_weekend else 22000
                        # 30 days * 30000 avg = 900,000 requests (triggers warning since > 800k)
                        cost = 0.0 # Free tier limit is 1,000,000 requests. Still under 1M, cost is $0.
                    elif s_name == "Amazon Relational Database Service":
                        usage = 24.0 # 24 hrs a day * 30 days = 720 hours (within 750 hours limit)
                        cost = 0.0
                    elif s_name == "Amazon Elastic Block Store":
                        # 32 GB volume (exceeds 30 GB limit)
                        usage = 32.0 
                        cost = (usage - 30.0) * 0.10 # $0.10 per GB-Month for gp2 over limit
                    elif s_name == "AmazonCloudWatch":
                        # 11 GB total (exceeds 10 GB limit)
                        usage = 0.3 + (i * 0.01) # Cumulative CW Logs
                        cost = 0.0 if usage <= 10.0 else (usage - 10.0) * 0.50
                    elif s_name == "AWS Data Transfer":
                        usage = 1.0 + (i * 0.1) # Cumulative
                        cost = 0.0
                    
                    groups.append({
                        "Keys": [s_name],
                        "Metrics": {
                            "UnblendedCost": {"Amount": f"{cost:.4f}", "Unit": "USD"},
                            "UsageQuantity": {"Amount": f"{usage:.4f}", "Unit": unit}
                        }
                    })
            else:
                # Simple aggregate daily cost (sum of all service costs)
                # Compute total cost for this day based on service mock rates
                total_day_cost = 0.0
                if i >= 15:
                    total_day_cost += (48.0 - 24.0) * 0.0116 # Second EC2 instance charge
                s3_usage = 0.1 + (i * 0.16)
                if s3_usage > 5.0:
                    total_day_cost += (s3_usage - 5.0) * 0.023
                ebs_usage = 32.0
                total_day_cost += (ebs_usage - 30.0) * 0.10 / 30.0 # Pro-rated daily
                
                groups.append({
                    "Keys": [],
                    "Metrics": {
                        "UnblendedCost": {"Amount": f"{total_day_cost:.4f}", "Unit": "USD"},
                        "UsageQuantity": {"Amount": f"{48.0 + s3_usage:.4f}", "Unit": "Mix"}
                    }
                })
            
            results_by_time.append({
                "TimePeriod": time_frame,
                "Total": {
                    "UnblendedCost": {"Amount": f"{sum(float(g['Metrics']['UnblendedCost']['Amount']) for g in groups):.4f}", "Unit": "USD"}
                },
                "Groups": groups,
                "Estimated": True
            })
            
        return {"ResultsByTime": results_by_time}
        
    def get_cost_forecast(self, **kwargs) -> Dict[str, Any]:
        """Simulates Cost Forecast response."""
        # Forecast estimated cost for this month to be around $1.42
        return {
            "Total": {"Amount": "1.42", "Unit": "USD"},
            "ForecastResultsByTime": [
                {
                    "TimePeriod": {"Start": "2026-07-01", "End": "2026-07-31"},
                    "MeanValue": "1.42",
                    "PredictionIntervalLowerBound": "1.20",
                    "PredictionIntervalUpperBound": "1.65"
                }
            ]
        }


class AWSClientManager:
    """Manages AWS credentials and returns active boto3 clients or mock fallbacks."""
    
    def __init__(self):
        self.mock_mode = settings.AWS_MOCK_MODE
        self.region = settings.AWS_REGION
        self.ce_client = None
        self.cw_client = None
        
        if not self.mock_mode:
            try:
                logger.info("Initializing active AWS connection session...")
                self.session = boto3.Session(
                    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                    region_name=self.region
                )
                # Verify credentials with STS
                sts = self.session.client('sts')
                identity = sts.get_caller_identity()
                logger.info(f"Connected to AWS successfully. Account ID: {identity.get('Account')}")
                
                self.ce_client = self.session.client('ce', region_name='us-east-1') # CE is always US East 1
                self.cw_client = self.session.client('cloudwatch', region_name=self.region)
            except Exception as e:
                logger.warning(f"AWS Credential verification failed: {e}. Falling back to Mock Mode.")
                self.mock_mode = True
                
        if self.mock_mode:
            self.ce_client = MockCEClient()
            self.cw_client = None # Not needed in mock mode

    def get_ce_client(self) -> Any:
        """Returns initialized Cost Explorer client (real or mock)."""
        return self.ce_client

    def is_mock(self) -> bool:
        """Returns True if running in Mock Mode."""
        return self.mock_mode
