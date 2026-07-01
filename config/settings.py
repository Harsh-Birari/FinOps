import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Project Root Directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Database Settings
DB_RELATIVE_PATH = os.getenv("DATABASE_PATH", "database/finops.db")
DATABASE_PATH = BASE_DIR / DB_RELATIVE_PATH

# Ensure database directory exists
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

# AWS Settings
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# Mock Mode Toggle
# If credentials are not set, force Mock Mode to True
_has_creds = bool(AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY)
AWS_MOCK_MODE = os.getenv("AWS_MOCK_MODE", "True").lower() in ("true", "1", "yes") or not _has_creds

# Threshold Configuration Path
THRESHOLDS_PATH = BASE_DIR / "config" / "thresholds.json"

# Logging Settings
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / "app.log"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# Report directories
REPORTS_DIR = BASE_DIR / "reports"
REPORTS_DIR.mkdir(exist_ok=True)

# AWS Service Normalization Map
# Maps Cost Explorer service names to standard internal shorthand keys
SERVICE_NAME_MAP = {
    "Amazon Elastic Compute Cloud - Compute": "EC2",
    "AmazonEC2": "EC2",
    "Amazon Simple Storage Service": "S3",
    "AmazonS3": "S3",
    "AWS Lambda": "Lambda",
    "AmazonCloudWatch": "CloudWatch",
    "Amazon Elastic Block Store": "EBS",
    "Amazon Relational Database Service": "RDS",
    "AmazonRDS": "RDS",
    "AWS Data Transfer": "DataTransfer",
    "AWS Identity and Access Management": "IAM"
}

# Standard usage type filters/groups for Cost Explorer
USAGE_TYPE_GROUPS = {
    "EC2": ["BoxUsage:", "HostUsage:"],
    "S3": ["TimedStorage-ByteHrs", "Requests-"],
    "Lambda": ["Request", "Lambda-GB-Second"],
    "CloudWatch": ["DataProcessing-Bytes", "MetricMonitorUsage"],
    "EBS": ["VolumeUsage:"],
    "RDS": ["InstanceUsage:"],
    "DataTransfer": ["DataTransfer-Out-Bytes", "DataTransfer-Regional-Bytes"]
}
