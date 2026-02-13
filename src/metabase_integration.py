"""
Metabase Integration for Worker App

This module connects to Airbyte's internal Metabase to fetch official worker usage data.
The official data uses CPU compute-based calculations (max_total_nodes) which is more
accurate than our job-count-based estimation.

Usage:
    from src.metabase_integration import MetabaseWorkerData

    # Initialize with credentials
    mb = MetabaseWorkerData(
        metabase_url="https://your-metabase-instance.com",
        api_key="your_api_key"  # or use username/password
    )

    # Get worker data for an organization
    data = mb.get_worker_usage(org_id="cdabab00-6784-4732-ba3a-fb19088fb969")
"""

import os
import pandas as pd
import numpy as np
from typing import Optional, Dict, Any, Union
from datetime import datetime, timedelta


class MetabaseWorkerData:
    """
    Fetches official worker usage data from Airbyte's internal Metabase.

    The official calculation uses:
    - max_total_nodes: CPU compute-based worker count
    - max_active_connections: Concurrent connection count
    - max_contracted_workers: Customer's contracted worker limit
    """

    def __init__(
        self,
        metabase_url: Optional[str] = None,
        api_key: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None
    ):
        """
        Initialize Metabase connection.

        Args:
            metabase_url: Base URL of Metabase instance (or env: METABASE_URL)
            api_key: Metabase API key (or env: METABASE_API_KEY)
            username: Metabase username (or env: METABASE_USERNAME)
            password: Metabase password (or env: METABASE_PASSWORD)
        """
        self.metabase_url = metabase_url or os.environ.get("METABASE_URL")
        self.api_key = api_key or os.environ.get("METABASE_API_KEY")
        self.username = username or os.environ.get("METABASE_USERNAME")
        self.password = password or os.environ.get("METABASE_PASSWORD")

        self._client = None
        self._connected = False

    def connect(self) -> bool:
        """
        Establish connection to Metabase.

        Returns:
            True if connection successful, False otherwise
        """
        try:
            from metabase_api import Metabase_API

            if not self.metabase_url:
                raise ValueError("Metabase URL not configured. Set METABASE_URL env var.")

            if self.api_key:
                self._client = Metabase_API(self.metabase_url, api_key=self.api_key)
            elif self.username and self.password:
                self._client = Metabase_API(self.metabase_url, self.username, self.password)
            else:
                raise ValueError(
                    "No authentication configured. "
                    "Set METABASE_API_KEY or METABASE_USERNAME/METABASE_PASSWORD env vars."
                )

            self._connected = True
            return True

        except ImportError:
            print("Error: metabase-api not installed. Run: pip install metabase-api")
            return False
        except Exception as e:
            print(f"Error connecting to Metabase: {e}")
            return False

    def get_worker_usage_from_question(
        self,
        question_id: int,
        parameters: Optional[Dict[str, Any]] = None
    ) -> pd.DataFrame:
        """
        Fetch worker usage data from a saved Metabase question.

        Args:
            question_id: The ID of the saved question in Metabase
            parameters: Optional parameters to pass to the question (e.g., org_id filter)

        Returns:
            DataFrame with columns: timestamp, max_total_nodes, max_contracted_workers, max_active_connections
        """
        if not self._connected:
            self.connect()

        try:
            # Execute the saved question
            result = self._client.get(f"/api/card/{question_id}/query/json", parameters=parameters)

            # Convert to DataFrame
            df = pd.DataFrame(result)

            # Ensure expected columns exist
            expected_cols = ['timestamp', 'max_total_nodes', 'max_contracted_workers', 'max_active_connections']
            for col in expected_cols:
                if col not in df.columns:
                    print(f"Warning: Expected column '{col}' not found in Metabase result")

            return df

        except Exception as e:
            print(f"Error fetching question {question_id}: {e}")
            return pd.DataFrame()

    def get_worker_usage_from_csv(self, csv_path: str) -> pd.DataFrame:
        """
        Load worker usage data from a CSV export (for offline/testing use).

        This is useful when:
        - Metabase credentials are not available
        - Testing with exported data
        - The user has manually downloaded data from Metabase

        Args:
            csv_path: Path to the CSV file exported from Metabase

        Returns:
            DataFrame with worker usage data
        """
        df = pd.read_csv(csv_path)

        # Parse timestamp if needed
        if 'timestamp' in df.columns:
            df['timestamp'] = pd.to_datetime(df['timestamp'])

        return df

    def analyze_worker_usage(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Analyze worker usage data and return key metrics.

        Args:
            df: DataFrame with worker usage data (from Metabase or CSV)

        Returns:
            Dictionary with analysis results
        """
        if df.empty:
            return {"error": "No data provided"}

        workers = df['max_total_nodes']
        connections = df['max_active_connections']
        contracted = df['max_contracted_workers'].iloc[0] if 'max_contracted_workers' in df.columns else None

        # Calculate statistics
        analysis = {
            "data_period": {
                "start": str(df['timestamp'].min()) if 'timestamp' in df.columns else "unknown",
                "end": str(df['timestamp'].max()) if 'timestamp' in df.columns else "unknown",
                "data_points": len(df)
            },
            "worker_stats": {
                "max": round(workers.max(), 1),
                "p99": round(np.percentile(workers, 99), 1),
                "p95": round(np.percentile(workers, 95), 1),
                "p90": round(np.percentile(workers, 90), 1),
                "median": round(workers.median(), 1),
                "average": round(workers.mean(), 1),
                "min": round(workers.min(), 1)
            },
            "connection_stats": {
                "max": int(connections.max()),
                "p99": int(np.percentile(connections, 99)),
                "average": round(connections.mean(), 1)
            },
            "contract": {
                "contracted_workers": contracted,
                "over_compliance_p99": round(np.percentile(workers, 99) - contracted, 1) if contracted else None,
                "over_compliance_max": round(workers.max() - contracted, 1) if contracted else None
            },
            "ratio_analysis": {
                "avg_workers_per_connection": round(workers.mean() / connections.mean(), 3) if connections.mean() > 0 else None,
                "peak_workers_per_connection": round(workers.max() / connections.max(), 3) if connections.max() > 0 else None,
                "note": "Official uses ~0.53 workers/connection at peak, not 0.20 (1/5)"
            }
        }

        # Find peak hours
        if 'timestamp' in df.columns:
            df['hour'] = pd.to_datetime(df['timestamp']).dt.hour
            hourly_avg = df.groupby('hour')['max_total_nodes'].mean()
            peak_hour = hourly_avg.idxmax()
            analysis["peak_hour"] = {
                "hour_utc": int(peak_hour),
                "avg_workers": round(hourly_avg[peak_hour], 1)
            }

        return analysis

    def generate_report(self, df: pd.DataFrame, org_name: str = "Customer") -> str:
        """
        Generate a formatted markdown report from worker usage data.

        Args:
            df: DataFrame with worker usage data
            org_name: Name of the organization for the report

        Returns:
            Markdown formatted report string
        """
        analysis = self.analyze_worker_usage(df)

        if "error" in analysis:
            return f"Error: {analysis['error']}"

        report = f"""# Official Worker Usage Report: {org_name}

**Data Period:** {analysis['data_period']['start']} to {analysis['data_period']['end']}
**Data Points:** {analysis['data_period']['data_points']} hours

## Worker Statistics (Official Metabase Data)

| Metric | Value |
|--------|-------|
| **Peak Workers** | {analysis['worker_stats']['max']} |
| **P99 Workers** | {analysis['worker_stats']['p99']} |
| P95 Workers | {analysis['worker_stats']['p95']} |
| Median Workers | {analysis['worker_stats']['median']} |
| Average Workers | {analysis['worker_stats']['average']} |

## Connection Statistics

| Metric | Value |
|--------|-------|
| Peak Concurrent Connections | {analysis['connection_stats']['max']} |
| P99 Connections | {analysis['connection_stats']['p99']} |
| Average Connections | {analysis['connection_stats']['average']} |

## Contract Compliance
"""

        if analysis['contract']['contracted_workers']:
            report += f"""
| Metric | Value |
|--------|-------|
| Contracted Workers | {analysis['contract']['contracted_workers']} |
| **Over Compliance (P99)** | **{analysis['contract']['over_compliance_p99']} workers** |
| Over Compliance (Max) | {analysis['contract']['over_compliance_max']} workers |
"""
        else:
            report += "\n*Contract information not available*\n"

        if 'peak_hour' in analysis:
            report += f"""
## Peak Usage Pattern

- **Peak Hour:** {analysis['peak_hour']['hour_utc']:02d}:00 UTC
- **Average Workers at Peak:** {analysis['peak_hour']['avg_workers']}

## Methodology Note

This report uses **official Metabase data** based on CPU compute (`max_total_nodes`).
- Average ratio: ~{analysis['ratio_analysis']['avg_workers_per_connection']} workers per connection
- Peak ratio: ~{analysis['ratio_analysis']['peak_workers_per_connection']} workers per connection
- This is more accurate than simple formula-based estimates (conn/5)
"""

        return report


def analyze_csv_file(csv_path: str, org_name: str = "Customer") -> None:
    """
    Quick utility to analyze a CSV export from Metabase.

    Usage:
        python -m src.metabase_integration /path/to/export.csv "Customer Name"
    """
    mb = MetabaseWorkerData()
    df = mb.get_worker_usage_from_csv(csv_path)

    print(mb.generate_report(df, org_name))
    print("\n" + "="*50)
    print("Raw Analysis Data:")
    print("="*50)

    import json
    analysis = mb.analyze_worker_usage(df)
    print(json.dumps(analysis, indent=2, default=str))


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python -m src.metabase_integration <csv_path> [org_name]")
        print()
        print("Example:")
        print("  python -m src.metabase_integration /path/to/worker_data.csv 'Miro'")
        sys.exit(1)

    csv_path = sys.argv[1]
    org_name = sys.argv[2] if len(sys.argv) > 2 else "Customer"

    analyze_csv_file(csv_path, org_name)
