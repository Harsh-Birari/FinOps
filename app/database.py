import sqlite3
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional

logger = logging.getLogger("finops")

class DatabaseManager:
    """Manages SQLite database tables, queries, and connection lifecycles."""
    
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Returns a connection with dictionary-like row access."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        """Initializes tables in SQLite database if they do not exist."""
        logger.info(f"Initializing database at: {self.db_path}")
        
        create_queries = [
            """
            CREATE TABLE IF NOT EXISTS daily_cost (
                date TEXT PRIMARY KEY,
                cost REAL NOT NULL,
                currency TEXT NOT NULL
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS service_cost (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                service TEXT NOT NULL,
                cost REAL NOT NULL,
                currency TEXT NOT NULL,
                UNIQUE(date, service)
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS usage_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                service TEXT NOT NULL,
                usage_type TEXT NOT NULL,
                usage_amount REAL NOT NULL,
                usage_unit TEXT NOT NULL,
                limit_amount REAL NOT NULL,
                usage_percentage REAL NOT NULL,
                UNIQUE(date, service, usage_type)
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                service TEXT NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                threshold_value REAL NOT NULL,
                actual_value REAL NOT NULL,
                status TEXT NOT NULL
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS weekly_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_date TEXT NOT NULL,
                markdown_path TEXT NOT NULL,
                csv_path TEXT NOT NULL,
                estimated_bill REAL NOT NULL
            );
            """
        ]

        with self._get_connection() as conn:
            cursor = conn.cursor()
            for query in create_queries:
                cursor.execute(query)
            conn.commit()
        logger.debug("Database tables successfully initialized.")

    def save_daily_costs(self, costs: List[Dict[str, Any]]) -> None:
        """Saves daily cost records, replacing duplicates on the same date."""
        query = "INSERT OR REPLACE INTO daily_cost (date, cost, currency) VALUES (?, ?, ?)"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            for c in costs:
                cursor.execute(query, (c['date'], c['cost'], c['currency']))
            conn.commit()
        logger.debug(f"Saved {len(costs)} daily cost records to database.")

    def save_service_costs(self, service_costs: List[Dict[str, Any]]) -> None:
        """Saves service cost records, replacing duplicates on same date/service."""
        query = "INSERT OR REPLACE INTO service_cost (date, service, cost, currency) VALUES (?, ?, ?, ?)"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            for sc in service_costs:
                cursor.execute(query, (sc['date'], sc['service'], sc['cost'], sc['currency']))
            conn.commit()
        logger.debug(f"Saved {len(service_costs)} service cost records to database.")

    def save_usage_history(self, usage_records: List[Dict[str, Any]]) -> None:
        """Saves service usage metrics, replacing duplicates."""
        query = """
            INSERT OR REPLACE INTO usage_history 
            (date, service, usage_type, usage_amount, usage_unit, limit_amount, usage_percentage) 
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            for ur in usage_records:
                cursor.execute(query, (
                    ur['date'], ur['service'], ur['usage_type'], 
                    ur['usage_amount'], ur['usage_unit'], ur['limit_amount'], 
                    ur['usage_percentage']
                ))
            conn.commit()
        logger.debug(f"Saved {len(usage_records)} usage history records to database.")

    def save_alert(self, alert: Dict[str, Any]) -> None:
        """Saves a single alert record."""
        query = """
            INSERT INTO alerts (timestamp, service, severity, message, threshold_value, actual_value, status) 
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (
                alert['timestamp'], alert['service'], alert['severity'], 
                alert['message'], alert['threshold_value'], alert['actual_value'], 
                alert['status']
            ))
            conn.commit()
        logger.debug(f"Saved alert for {alert['service']} to database.")

    def get_latest_alerts(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Retrieves latest alerts."""
        query = "SELECT * FROM alerts ORDER BY timestamp DESC LIMIT ?"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def get_active_alerts(self) -> List[Dict[str, Any]]:
        """Retrieves active alerts."""
        query = "SELECT * FROM alerts WHERE status = 'ACTIVE' ORDER BY timestamp DESC"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            return [dict(row) for row in cursor.fetchall()]

    def update_alert_status(self, alert_id: int, status: str) -> None:
        """Updates alert status (e.g. ACTIVE to RESOLVED)."""
        query = "UPDATE alerts SET status = ? WHERE id = ?"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (status, alert_id))
            conn.commit()
        logger.debug(f"Updated alert ID {alert_id} to status: {status}")

    def save_weekly_report(self, report: Dict[str, Any]) -> None:
        """Saves a weekly report registry."""
        query = """
            INSERT INTO weekly_reports (report_date, markdown_path, csv_path, estimated_bill) 
            VALUES (?, ?, ?, ?)
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (
                report['report_date'], report['markdown_path'], 
                report['csv_path'], report['estimated_bill']
            ))
            conn.commit()
        logger.debug(f"Saved weekly report for date {report['report_date']} to database.")

    def get_daily_costs(self, limit: int = 30) -> List[Dict[str, Any]]:
        """Fetches daily cost history."""
        query = "SELECT date, cost, currency FROM daily_cost ORDER BY date DESC LIMIT ?"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def get_service_costs(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Fetches service cost records."""
        query = "SELECT date, service, cost, currency FROM service_cost ORDER BY date DESC, cost DESC LIMIT ?"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def get_latest_usage(self) -> List[Dict[str, Any]]:
        """Gets the most recent usage records for each tracked service."""
        query = """
            SELECT uh.* 
            FROM usage_history uh
            INNER JOIN (
                SELECT service, usage_type, MAX(date) as max_date 
                FROM usage_history 
                GROUP BY service, usage_type
            ) latest ON uh.service = latest.service 
                    AND uh.usage_type = latest.usage_type 
                    AND uh.date = latest.max_date
            ORDER BY uh.usage_percentage DESC
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            return [dict(row) for row in cursor.fetchall()]

    def get_weekly_reports(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Gets all stored weekly reports."""
        query = "SELECT * FROM weekly_reports ORDER BY report_date DESC LIMIT ?"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (limit,))
            return [dict(row) for row in cursor.fetchall()]

    def get_cost_summary_by_service(self) -> List[Dict[str, Any]]:
        """Returns total unblended cost grouped by service for the last 30 days."""
        query = """
            SELECT service, SUM(cost) as total_cost, currency 
            FROM service_cost 
            GROUP BY service, currency 
            ORDER BY total_cost DESC
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            return [dict(row) for row in cursor.fetchall()]
            
    def get_monthly_total_cost(self) -> float:
        """Returns the sum of all daily costs for the current recorded month."""
        query = "SELECT SUM(cost) as total FROM daily_cost"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query)
            row = cursor.fetchone()
            return row['total'] if row and row['total'] is not None else 0.0
            
    def clear_database(self) -> None:
        """Helper to clear database for testing/mock reload."""
        tables = ['daily_cost', 'service_cost', 'usage_history', 'alerts', 'weekly_reports']
        with self._get_connection() as conn:
            cursor = conn.cursor()
            for t in tables:
                cursor.execute(f"DELETE FROM {t}")
            conn.commit()
        logger.warning("All database tables have been cleared.")
