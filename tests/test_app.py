import unittest
import os
from pathlib import Path
from datetime import datetime

from app.database import DatabaseManager
from app.parser import parse_daily_costs, parse_service_costs, parse_usage_history
from app.alerts import AlertEvaluator

class TestFinOpsDashboard(unittest.TestCase):
    
    def setUp(self):
        # Create a test database file
        self.db_path = Path(__file__).resolve().parent.parent / "database" / "test_finops.db"
        self.db = DatabaseManager(self.db_path)
        
        self.thresholds = {
            "EC2": {
                "limit": 750.0,
                "unit": "Hrs",
                "warning_pct": 70.0,
                "critical_pct": 90.0,
                "description": "EC2 Compute"
            },
            "S3": {
                "limit": 5.0,
                "unit": "GB",
                "warning_pct": 80.0,
                "critical_pct": 95.0,
                "description": "S3 Storage"
            },
            "MonthlyEstimatedCost": {
                "limit": 0.0,
                "unit": "USD",
                "warning_pct": 0.0,
                "critical_pct": 0.0,
                "description": "Cost Limit"
            }
        }

    def tearDown(self):
        # Remove test database file
        self.db.clear_database()
        if self.db_path.exists():
            try:
                # Close connection if open, but Python gc or sqlite gc might hold lock. 
                # We can try to unlink, catching permissions errors on Windows.
                self.db_path.unlink()
            except PermissionError:
                pass

    def test_database_initialization(self):
        """Verify database tables are created correctly on setup."""
        with self.db._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row['name'] for row in cursor.fetchall()]
            
        self.assertIn("daily_cost", tables)
        self.assertIn("service_cost", tables)
        self.assertIn("usage_history", tables)
        self.assertIn("alerts", tables)
        self.assertIn("weekly_reports", tables)

    def test_daily_cost_upsert(self):
        """Verify inserting and querying daily costs, including overwrites."""
        costs = [
            {"date": "2026-06-01", "cost": 0.12, "currency": "USD"},
            {"date": "2026-06-02", "cost": 0.15, "currency": "USD"}
        ]
        self.db.save_daily_costs(costs)
        
        # Query and assert
        records = self.db.get_daily_costs()
        self.assertEqual(len(records), 2)
        
        # Test replace logic: update 2026-06-01
        update_costs = [{"date": "2026-06-01", "cost": 0.20, "currency": "USD"}]
        self.db.save_daily_costs(update_costs)
        
        records_after = self.db.get_daily_costs()
        self.assertEqual(len(records_after), 2)
        
        # Order is DESC by date
        first_rec = next(r for r in records_after if r['date'] == "2026-06-01")
        self.assertEqual(first_rec['cost'], 0.20)

    def test_parser_daily_cost(self):
        """Verify parser converts raw Cost Explorer output format correctly."""
        raw_ce_response = {
            "ResultsByTime": [
                {
                    "TimePeriod": {"Start": "2026-06-01", "End": "2026-06-02"},
                    "Total": {
                        "UnblendedCost": {"Amount": "1.2345", "Unit": "USD"}
                    },
                    "Groups": [],
                    "Estimated": True
                }
            ]
        }
        parsed = parse_daily_costs(raw_ce_response)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]['date'], "2026-06-01")
        self.assertEqual(parsed[0]['cost'], 1.2345)
        self.assertEqual(parsed[0]['currency'], "USD")

    def test_parser_service_cost(self):
        """Verify service-wise cost parser works with dimension GroupBy results."""
        raw_ce_response = {
            "ResultsByTime": [
                {
                    "TimePeriod": {"Start": "2026-06-01", "End": "2026-06-02"},
                    "Groups": [
                        {
                            "Keys": ["Amazon Elastic Compute Cloud - Compute"],
                            "Metrics": {
                                "UnblendedCost": {"Amount": "0.45", "Unit": "USD"}
                            }
                        },
                        {
                            "Keys": ["Amazon Simple Storage Service"],
                            "Metrics": {
                                "UnblendedCost": {"Amount": "0.10", "Unit": "USD"}
                            }
                        }
                    ]
                }
            ]
        }
        parsed = parse_service_costs(raw_ce_response)
        self.assertEqual(len(parsed), 2)
        
        ec2_parsed = next(x for x in parsed if x['service'] == "EC2")
        self.assertEqual(ec2_parsed['cost'], 0.45)
        
        s3_parsed = next(x for x in parsed if x['service'] == "S3")
        self.assertEqual(s3_parsed['cost'], 0.10)

    def test_alerts_logic_thresholds(self):
        """Verify alert evaluation rules trigger active warning and critical events."""
        evaluator = AlertEvaluator(self.db, self.thresholds)
        
        # Mock usage records
        usage_records = [
            # S3 at 85% (Warning threshold is 80%, Critical is 95%)
            {
                "date": "2026-06-01",
                "service": "S3",
                "usage_type": "S3 Storage",
                "usage_amount": 4.25,
                "usage_unit": "GB",
                "limit_amount": 5.0,
                "usage_percentage": 85.0
            },
            # EC2 at 65% (Warning threshold is 70%) - Safe
            {
                "date": "2026-06-01",
                "service": "EC2",
                "usage_type": "EC2 Compute",
                "usage_amount": 487.5,
                "usage_unit": "Hrs",
                "limit_amount": 750.0,
                "usage_percentage": 65.0
            }
        ]
        
        # 1. Run evaluation with estimated cost = $0
        triggered = evaluator.evaluate_all(usage_records, 0.0)
        self.assertEqual(len(triggered), 1)
        self.assertEqual(triggered[0]['service'], "S3")
        self.assertEqual(triggered[0]['severity'], "WARNING")
        
        # Verify saved to DB
        active_alerts = self.db.get_active_alerts()
        self.assertEqual(len(active_alerts), 1)
        self.assertEqual(active_alerts[0]['service'], "S3")
        self.assertEqual(active_alerts[0]['severity'], "WARNING")

        # 2. Run evaluation with estimated cost > $0 (should trigger cost alert)
        triggered_2 = evaluator.evaluate_all(usage_records, 0.50)
        # S3 warning is already active, so only the CostExplorer critical alert should trigger
        self.assertEqual(len(triggered_2), 1)
        self.assertEqual(triggered_2[0]['service'], "CostExplorer")
        self.assertEqual(triggered_2[0]['severity'], "CRITICAL")
        
        # Total active alerts in DB should now be 2
        active_alerts_2 = self.db.get_active_alerts()
        self.assertEqual(len(active_alerts_2), 2)
        
        # 3. Simulate usage drop below warnings (resolution check)
        safe_usage = [
            {
                "date": "2026-06-02",
                "service": "S3",
                "usage_type": "S3 Storage",
                "usage_amount": 3.0,
                "usage_unit": "GB",
                "limit_amount": 5.0,
                "usage_percentage": 60.0
            }
        ]
        evaluator.evaluate_all(safe_usage, 0.0)
        
        # S3 alert should be resolved. Only CostExplorer (active due to logic not evaluated since no records? No, 
        # cost is 0.0, so CostExplorer should also be resolved)
        active_alerts_3 = self.db.get_active_alerts()
        self.assertEqual(len(active_alerts_3), 0)

if __name__ == "__main__":
    unittest.main()
