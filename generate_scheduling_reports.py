#!/usr/bin/env python3
"""
Generate Worker Utilization Reports for all customers.

This script automatically determines the appropriate report type:
- OVER-UTILIZED (P99 > contracted): Scheduling Optimization Report with rescheduling recommendations
- NEAR-CAPACITY (85-100%): Scheduling Optimization Report with proactive recommendations
- UNDER-UTILIZED (< 85%): Capacity Analysis Report showing headroom and growth potential

Key Features:
- Auto-selects report type based on utilization level
- Enhanced confidence calculation using actual job history from Airbyte Cloud API
- 10+ days of job history analysis for high-confidence rescheduling recommendations

Data Sources:
- Airbyte Cloud API (via PyAirbyte): Real connection schedules and job history
- Metabase: Historical worker usage and hourly patterns
- Mock data: Fallback when API access unavailable

Usage:
    # Generate reports for ALL customers (auto-selects type):
    python generate_scheduling_reports.py --use-airbyte-api

    # Generate only over-utilized scheduling reports (legacy mode):
    python generate_scheduling_reports.py --use-airbyte-api --over-utilized-only

    # Generate only under-utilized capacity reports:
    python generate_scheduling_reports.py --use-airbyte-api --under-utilized-only

    # Specific customers:
    python generate_scheduling_reports.py --use-airbyte-api --customers "Miro,PetDesk"

    # Dry run (show which customers would get which report type):
    python generate_scheduling_reports.py --dry-run

Environment Variables (for Airbyte Cloud API):
    AIRBYTE_CLOUD_CLIENT_ID: API client ID
    AIRBYTE_CLOUD_CLIENT_SECRET: API client secret

Note: When using --use-airbyte-api, the script will attempt to look up the
customer's Airbyte Cloud organization and fetch actual connection schedules.
Job history is fetched to provide high-confidence rescheduling recommendations.
"""

import os
import sys
import json
import argparse
from datetime import datetime
from typing import Any, Dict, List, Optional

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.metabase_worker_data import get_capacity_status
from src.scheduling_optimization_report import (
    generate_scheduling_optimization_report,
    should_generate_scheduling_report,
)
from src.underutilization_report import (
    generate_underutilization_report,
    should_generate_underutilization_report,
)
from src.job_history_analyzer import (
    fetch_and_analyze_job_history,
)
from src.scheduling_queries import (
    build_connection_summary_query,
    build_peak_connections_query,
    parse_connection_summary_result,
    parse_peak_connections_result,
    identify_peak_hours,
    identify_quiet_hours,
)
from src.airbyte_cloud_data import (
    fetch_workspace_connection_data,
    fetch_workspaces_for_organization,
    fetch_connections_for_organization,
    get_all_connections_for_report,
    find_organization_by_name,
    transform_connections_for_report,
    get_organization_info,
    get_organization_name_variations,
    get_workspace_ids_for_customer,
    save_customer_org_mapping,
    CONFIRMED_ORG_MAPPINGS,
)
from src.credentials import get_airbyte_credentials, ensure_credentials_loaded

# Report configuration
REPORT_DATE = datetime.now().strftime("%Y-%m-%d")
OUTPUT_BASE = "/Users/ryanwaskewich/Documents/Claude/Worker/FinalReports"

# Data file paths (from generate_all_81_reports.py)
HOURLY_FILE = "/Users/ryanwaskewich/.claude/projects/-Users-ryanwaskewich-Documents-Claude-Worker/182d8964-234e-4989-ac91-62351650ebea/tool-results/mcp-metabase-execute_query-1769031152048.txt"

# Summary data for all organizations (same as generate_all_81_reports.py)
SUMMARY_DATA = [
    ["Alter Domus", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 0, 0, 0, 0, 0, 0],
    ["BTS", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2, 0.08, 1, 0.5, 0, 0],
    ["Birdeye", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2.6, 0.34, 1.6, 1.1, 0.2, 0],
    ["Blue Elephant Media", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2.7, 0.14, 1, 0.5, 0, 0],
    ["Brave Thinking Institute", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 2, 0.37, 1.5, 1, 0.5, 0],
    ["Bumble Inc", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 1.8, 0.32, 1, 0.7, 0.5, 0],
    ["Cart.com", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 100, 20.9, 2.54, 10.4, 7, 1.9, 0],
    ["Chime", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0.2, 0, 0, 0, 0, 0],
    ["Cloudinary", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0.6, 0.01, 0.2, 0, 0, 0],
    ["Coast", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1.1, 0.09, 0.6, 0.4, 0, 0],
    ["Curaleaf", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 3, 2.4, 0.06, 0.8, 0.4, 0, 0],
    ["DataCamp", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 3, 2.4, 0.76, 1.7, 1.4, 0.8, 0],
    ["Demandbase", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 5, 0.54, 2.2, 1.6, 0.4, 0],
    ["Emma Sleep", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 1.2, 0.24, 0.7, 0.5, 0, 0],
    ["Equals Money", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 4, 0.2, 0, 0, 0, 0, 0],
    ["Evolve", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 5, 1.73, 3.3, 2.8, 1.7, 0],
    ["Foodics", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0, 0, 0, 0, 0, 0],
    ["Fora Travel", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 1.7, 0.16, 1, 0.7, 0, 0],
    ["Ginetai Inc.", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0.2, 0, 0, 0, 0, 0],
    ["Giving Home Health Care", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0.5, 0, 0.2, 0, 0, 0],
    ["Gladly", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1.5, 0.05, 0.5, 0.5, 0, 0],
    ["HeliosX", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 7, 0.87, 3, 1.8, 0.7, 0],
    ["Infopro Digital", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1.9, 0.15, 0.9, 0.7, 0, 0],
    ["Ingersoll Rand", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1.4, 0.02, 0.4, 0.2, 0, 0],
    ["Inmarsat", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 2.9, 0.15, 2.3, 1, 0, 0],
    ["Jazwares", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1.2, 0.01, 0.5, 0, 0, 0],
    ["KORTX", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 4.2, 0.4, 2, 1, 0.4, 0],
    ["Kaluza", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0.6, 0.01, 0.2, 0.2, 0, 0],
    ["Kibeeri", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 4.1, 0.56, 2.9, 2.6, 0.2, 0],
    ["Kuda", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 10, 16.6, 4.33, 14.4, 13.2, 2.9, 0],
    ["LA Dodgers", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0, 0, 0, 0, 0, 0],
    ["MR MARVIS", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2, 0.35, 1.3, 1, 0.2, 0],
    ["Marigold", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1, 0.01, 0.2, 0, 0, 0],
    ["Mercury", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 0.5, 0.6, 0.02, 0.4, 0.2, 0, 0],
    ["Mewbourne Oil Co", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 10, 2.5, 0.01, 0.5, 0, 0, 0],
    ["Miro", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 3, 28.2, 0.92, 17.2, 2.5, 0.4, 0],
    ["Mitratech Holdings", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2.3, 0.44, 1.4, 1.1, 0.4, 0],
    ["Multi Health", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 3, 0.5, 0, 0, 0, 0, 0],
    ["Norstella", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 1.8, 0.2, 0.8, 0.6, 0.2, 0],
    ["Nuvo", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1.7, 0.23, 0.9, 0.7, 0.2, 0],
    ["OSOME", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 4, 3.9, 0.89, 2.4, 1.9, 0.9, 0],
    ["Octus (fka Reorg Research)", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 3, 4.4, 1.29, 2.8, 2.2, 1.2, 0],
    ["PacSun", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 5.5, 0.7, 2.5, 2, 0.5, 0],
    ["Paxos", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 1.2, 0.2, 1, 0.8, 0.2, 0],
    ["Perdue", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 3, 0.9, 0.09, 0.7, 0.4, 0, 0],
    ["PetDesk", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 5, 4, 0.53, 2.2, 1.5, 0.5, 0],
    ["Preply", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 2.3, 0.26, 1.6, 1.2, 0.2, 0],
    ["Project Management Institute", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0.7, 0.04, 0.5, 0.2, 0, 0],
    ["Pylon", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1, 0.33, 0.5, 0.5, 0.5, 0],
    ["Rakuten Viki", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 5, 0.27, 2.2, 1.7, 0, 0],
    ["Recharge", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 7.5, 0.52, 4.5, 2.5, 0, 0],
    ["Rithm Capital Corp", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 14.2, 0.09, 1, 0.2, 0, 0],
    ["Rural King", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0, 0, 0, 0, 0, 0],
    ["Samaritan Ministries International", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 7, 0.06, 2, 0.2, 0, 0],
    ["Shionogi", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1.2, 0.04, 0.7, 0.2, 0, 0],
    ["Silverfin", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 4.2, 0.4, 2.2, 1.5, 0.2, 0],
    ["Skillz", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 1.2, 0.06, 0.4, 0.2, 0, 0],
    ["Smartwyre", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 3, 0.44, 2.5, 2.5, 0, 0],
    ["Spendesk", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 3.9, 0.86, 2.7, 1.9, 0.7, 0],
    ["Stuart", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 6, 1.8, 5.5, 5, 2, 0],
    ["SumUp", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2.4, 0.07, 0.6, 0.2, 0, 0],
    ["Symend", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 8, 7, 0.63, 6, 3.5, 0, 0],
    ["TargetBoard", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0, 0, 0, 0, 0, 0],
    ["TerrAscend", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2.2, 0.05, 0.6, 0.4, 0, 0],
    ["Thales", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 0.5, 0, 0, 0, 0, 0],
    ["TransnetYX", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0.5, 0.12, 0.5, 0.5, 0, 0],
    ["Uphold", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2, 0.35, 1.6, 1.4, 0.2, 0],
    ["Usercentrics", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 4.2, 0.05, 0.4, 0.2, 0, 0],
    ["WeWork", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 4, 11, 1.66, 6, 4.5, 1.5, 0],
    ["Ya Ya Creations", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 2.1, 0.33, 1.2, 0.9, 0.2, 0],
    ["deacero.com", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 3, 12, 2.26, 5.5, 4.5, 2, 0],
    ["demonware", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 0.8, 0.13, 0.4, 0.4, 0, 0],
    ["eblusolutions.com", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 5, 0.44, 3, 2.5, 0, 0],
    ["finanzen.net", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 4.5, 0.02, 0.2, 0.2, 0, 0],
    ["fueled.io", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 3.9, 0.88, 2.1, 1.7, 0.9, 0],
    ["healf", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 3, 0.43, 1.5, 1.1, 0.4, 0],
    ["MDPanel", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2, 1.0, 2.0, 1.8, 1.5, 1.2],
    ["idealo", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 0.8, 0.01, 0.4, 0, 0, 0],
    ["maple.com", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 3, 0, 0, 0, 0, 0, 0],
    ["myPOS", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2.6, 0.11, 1.2, 0.4, 0, 0],
    ["reef.ai", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 2, 4.9, 0.43, 2.2, 1.2, 0.5, 0],
    ["usebounce.com", "2025-12-22T21:33:00Z", "2026-01-21T16:04:00Z", 42872, 1, 2.4, 0.11, 1, 0.5, 0, 0],
]


def parse_summary_row(row: List) -> Dict[str, Any]:
    """Parse a summary row into a dictionary."""
    contracted = float(row[4])
    p99 = float(row[7])
    peak = float(row[5])
    avg = float(row[6])

    return {
        "account_name": row[0],
        "period_start": row[1],
        "period_end": row[2],
        "total_minutes": int(row[3]),
        "contracted_workers": contracted,
        "billing_workers": round(p99, 2),
        "p99_workers": round(p99, 2),
        "p95_workers": round(float(row[8]), 2),
        "median_workers": round(float(row[9]), 2),
        "peak_workers": round(peak, 2),
        "avg_workers": round(avg, 2),
        "min_workers": round(float(row[10]), 2),
        "billing_utilization_pct": round((p99 / contracted * 100) if contracted > 0 else 0, 1),
        "peak_utilization_pct": round((peak / contracted * 100) if contracted > 0 else 0, 1),
        "avg_utilization_pct": round((avg / contracted * 100) if contracted > 0 else 0, 1),
        "billing_headroom": round(contracted - p99, 2),
        "peak_headroom": round(contracted - peak, 2),
        "capacity_status": get_capacity_status(p99, contracted),
    }


def load_hourly_data(filepath: str) -> Dict[str, Dict[int, Dict[str, float]]]:
    """Load hourly data from JSON file."""
    try:
        with open(filepath, 'r') as f:
            data = json.load(f)

        # Extract the actual data from the wrapper
        if isinstance(data, list) and len(data) > 0:
            inner = json.loads(data[0]['text'])
            rows = inner.get('data', {}).get('rows', [])
        else:
            rows = []

        # Group by account_name
        hourly_by_account = {}
        for row in rows:
            account = row[0]
            hour = int(row[1])
            if account not in hourly_by_account:
                hourly_by_account[account] = {}
            hourly_by_account[account][hour] = {
                "avg_workers": round(float(row[2]), 2),
                "max_workers": round(float(row[3]), 2),
                "p99_workers": round(float(row[4]), 2),
            }

        return hourly_by_account
    except Exception as e:
        print(f"Warning: Could not load hourly data: {e}")
        return {}


def get_report_type(summary: Dict[str, Any]) -> str:
    """
    Determine which report type to generate based on utilization.

    Returns:
        "scheduling" for over-utilized/near-capacity (>= 85%)
        "underutilization" for under-utilized (< 85%)
        "skip" for customers with no data
    """
    contracted = summary.get("contracted_workers", 0)
    p99 = summary.get("p99_workers", 0)

    if contracted <= 0:
        return "skip"

    utilization_pct = (p99 / contracted) * 100

    if utilization_pct >= 85:
        return "scheduling"
    else:
        return "underutilization"


def filter_candidates(
    summary_data: List[List],
    specific_customers: Optional[List[str]] = None,
    over_utilized_only: bool = False,
    under_utilized_only: bool = False,
) -> List[Dict[str, Any]]:
    """
    Filter organizations that are candidates for reports.

    Args:
        summary_data: Raw summary data rows
        specific_customers: Optional list of specific customer names to include
        over_utilized_only: Only include over-utilized/near-capacity customers
        under_utilized_only: Only include under-utilized customers

    Returns:
        List of customer summaries with report_type field added
    """
    candidates = []

    for row in summary_data:
        summary = parse_summary_row(row)
        customer_name = summary["account_name"]

        # Filter to specific customers if provided
        if specific_customers:
            if customer_name not in specific_customers:
                continue

        # Determine report type
        report_type = get_report_type(summary)
        summary["report_type"] = report_type

        # Skip customers with no data
        if report_type == "skip":
            continue

        # Apply filters
        if over_utilized_only and report_type != "scheduling":
            continue
        if under_utilized_only and report_type != "underutilization":
            continue

        candidates.append(summary)

    # Sort by utilization (highest first)
    candidates.sort(
        key=lambda x: x.get("billing_utilization_pct", 0),
        reverse=True
    )

    return candidates


def generate_mock_connection_data(
    customer_name: str,
    hourly_data: Dict[int, Dict[str, float]],
) -> List[Dict[str, Any]]:
    """
    Generate mock connection data for testing when Metabase queries are not available.

    In production, this would be replaced with actual Metabase query results.
    """
    # Create mock connections based on hourly patterns
    connections = []
    peak_hours = identify_peak_hours(hourly_data, top_n=3)

    # Generate a few mock connections
    mock_sources = ["Salesforce", "HubSpot", "Stripe", "Postgres", "MySQL", "Google Sheets"]
    mock_dests = ["Snowflake", "BigQuery", "Redshift", "Postgres"]

    for i, hour in enumerate(peak_hours):
        connections.append({
            "connection_name": f"{customer_name} - {mock_sources[i % len(mock_sources)]} Sync",
            "connection_id": f"conn_{i}",
            "source": mock_sources[i % len(mock_sources)],
            "destination": mock_dests[i % len(mock_dests)],
            "typical_run_hour": hour,
            "total_jobs": 30 - i * 5,
            "avg_duration_minutes": 15 + i * 10,
            "schedule_type": "cron",
            "cron_expression": f"0 0 {hour} * * ?",
        })

    return connections


# =============================================================================
# Airbyte Cloud API Integration
# =============================================================================

# Customer name to organization name mappings are now centralized in
# src/airbyte_cloud_data.py (CONFIRMED_ORG_MAPPINGS).
# Use that module's functions to look up organizations.
#
# To add new mappings, update CONFIRMED_ORG_MAPPINGS in airbyte_cloud_data.py
# or use save_customer_org_mapping() to persist to WorkerCustomers/org_mappings.json


def fetch_airbyte_connection_data(
    customer_name: str,
    workspace_ids: Optional[List[str]] = None,
    jobs_limit: int = 20,
) -> Optional[List[Dict[str, Any]]]:
    """
    Fetch connection data from Airbyte Cloud API for a customer.

    Data source priority:
    1. Provided workspace IDs (--workspace-ids flag)
    2. Cached workspace IDs from WorkerCustomers/{customer}.json
    3. Organization ID from CONFIRMED_ORG_MAPPINGS → fetch workspaces → fetch connections
    4. None (fall back to mock data)

    Args:
        customer_name: Customer name (will be mapped to org name)
        workspace_ids: Optional list of specific workspace IDs to fetch
        jobs_limit: Number of recent jobs per connection

    Returns:
        List of connection data, or None if unable to fetch
    """
    # Get credentials (auto-loads from ~/.env if not in environment)
    try:
        client_id, client_secret = get_airbyte_credentials()
    except ValueError:
        print(f"  Warning: AIRBYTE_CLOUD credentials not found, skipping API fetch")
        print(f"  Hint: Set AIRBYTE_CLOUD_CLIENT_ID and AIRBYTE_CLOUD_CLIENT_SECRET in ~/.env or environment")
        return None

    try:
        # Priority 1: If workspace IDs provided directly, use them
        if workspace_ids:
            print(f"  Using provided workspace IDs: {len(workspace_ids)} workspace(s)")
            return get_all_connections_for_report(
                workspace_ids=workspace_ids,
                client_id=client_id,
                client_secret=client_secret,
                jobs_limit=jobs_limit,
            )

        # Priority 2: Use organization ID from CONFIRMED_ORG_MAPPINGS
        # (Preferred over cached IDs because it dynamically fetches accessible workspaces)
        org_info = get_organization_info(customer_name)
        if org_info:
            org_id, org_name = org_info
            print(f"  Found organization mapping: {org_name} (ID: {org_id[:8]}...)")
            print(f"  Fetching workspaces and connections via API...")

            # Use the org_id → workspaces → connections flow
            connections = fetch_connections_for_organization(
                organization_id=org_id,
                client_id=client_id,
                client_secret=client_secret,
                jobs_limit=jobs_limit,
            )

            if connections:
                print(f"  Retrieved {len(connections)} connection(s) from Airbyte Cloud")
                return connections
            else:
                print(f"  No connections found for organization")
                return None

        # Priority 3: Fall back to cached workspace IDs from previous sessions
        cached_workspace_ids = get_workspace_ids_for_customer(customer_name)
        if cached_workspace_ids:
            print(f"  Using cached workspace IDs: {len(cached_workspace_ids)} workspace(s)")
            return get_all_connections_for_report(
                workspace_ids=cached_workspace_ids,
                client_id=client_id,
                client_secret=client_secret,
                jobs_limit=jobs_limit,
            )

        # No mapping available
        variations = get_organization_name_variations(customer_name)
        print(f"  No organization mapping for '{customer_name}'")
        print(f"  Add mapping to CONFIRMED_ORG_MAPPINGS in src/airbyte_cloud_data.py")
        print(f"  Or use Metabase query to find org ID for this customer")

        return None

    except Exception as e:
        print(f"  Warning: Failed to fetch from Airbyte Cloud API: {e}")
        import traceback
        traceback.print_exc()
        return None


def get_connection_data(
    customer_name: str,
    hourly_data: Dict[int, Dict[str, float]],
    use_airbyte_api: bool = False,
    workspace_ids: Optional[List[str]] = None,
    jobs_limit: int = 20,
) -> List[Dict[str, Any]]:
    """
    Get connection data for a customer from the best available source.

    Priority:
    1. Airbyte Cloud API (if enabled and workspace IDs available)
    2. Mock data (fallback)

    Args:
        customer_name: Customer name
        hourly_data: Hourly worker usage data
        use_airbyte_api: Whether to attempt Airbyte Cloud API fetch
        workspace_ids: Optional workspace IDs for API fetch
        jobs_limit: Number of jobs to fetch per connection

    Returns:
        List of connection data for the report
    """
    if use_airbyte_api:
        api_data = fetch_airbyte_connection_data(
            customer_name=customer_name,
            workspace_ids=workspace_ids,
            jobs_limit=jobs_limit,
        )
        if api_data:
            print(f"  Using Airbyte Cloud API data ({len(api_data)} connections)")
            return api_data

    # Fallback to mock data
    mock_data = generate_mock_connection_data(customer_name, hourly_data)
    print(f"  Using mock connection data ({len(mock_data)} connections)")
    return mock_data


def main():
    """Main entry point for report generation."""
    parser = argparse.ArgumentParser(
        description="Generate Worker Utilization Reports (auto-selects type based on utilization)"
    )
    parser.add_argument(
        "--customers",
        type=str,
        help="Comma-separated list of specific customers to process"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show which customers would get reports without generating them"
    )
    parser.add_argument(
        "--over-utilized-only",
        action="store_true",
        help="Only generate scheduling reports for over-utilized/near-capacity customers (>= 85%%)"
    )
    parser.add_argument(
        "--under-utilized-only",
        action="store_true",
        help="Only generate capacity reports for under-utilized customers (< 85%%)"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=OUTPUT_BASE,
        help="Output directory for reports"
    )
    parser.add_argument(
        "--use-airbyte-api",
        action="store_true",
        help="Fetch connection data from Airbyte Cloud API (requires credentials)"
    )
    parser.add_argument(
        "--workspace-ids",
        type=str,
        help="Comma-separated list of workspace IDs to fetch connections from"
    )
    parser.add_argument(
        "--jobs-limit",
        type=int,
        default=100,
        help="Number of recent jobs to fetch per connection for confidence analysis (default: 100)"
    )
    parser.add_argument(
        "--skip-job-history",
        action="store_true",
        help="Skip job history analysis (faster but lower confidence estimates)"
    )

    args = parser.parse_args()

    # Parse workspace IDs if provided
    workspace_ids = None
    if args.workspace_ids:
        workspace_ids = [w.strip() for w in args.workspace_ids.split(",")]

    # Parse specific customers if provided
    specific_customers = None
    if args.customers:
        specific_customers = [c.strip() for c in args.customers.split(",")]

    print(f"Worker Utilization Report Generator")
    print(f"Report Date: {REPORT_DATE}")
    print(f"Output Directory: {args.output_dir}")
    print(f"Use Airbyte API: {args.use_airbyte_api}")
    print(f"Job History Analysis: {'Disabled' if args.skip_job_history else 'Enabled'}")
    if workspace_ids:
        print(f"Workspace IDs: {', '.join(workspace_ids)}")
    if args.over_utilized_only:
        print(f"Mode: Over-utilized/near-capacity only (scheduling reports)")
    elif args.under_utilized_only:
        print(f"Mode: Under-utilized only (capacity reports)")
    else:
        print(f"Mode: All customers (auto-select report type)")
    print("=" * 60)

    # Filter to candidates with report type classification
    candidates = filter_candidates(
        SUMMARY_DATA,
        specific_customers,
        over_utilized_only=args.over_utilized_only,
        under_utilized_only=args.under_utilized_only,
    )

    # Count by report type
    scheduling_count = sum(1 for c in candidates if c.get("report_type") == "scheduling")
    underutil_count = sum(1 for c in candidates if c.get("report_type") == "underutilization")

    print(f"\nFound {len(candidates)} candidate(s) for reports:")
    print(f"  - Scheduling Optimization Reports: {scheduling_count}")
    print(f"  - Capacity Analysis Reports: {underutil_count}")
    print()

    for c in candidates:
        status = c["capacity_status"]
        p99 = c["p99_workers"]
        contracted = c["contracted_workers"]
        util = c["billing_utilization_pct"]
        report_type = c.get("report_type", "unknown")
        type_label = "[SCHED]" if report_type == "scheduling" else "[CAPACITY]"
        print(f"  {type_label} {c['account_name']}: {status.upper()} (P99: {p99:.1f}/{contracted}, {util:.0f}%)")

    if args.dry_run:
        print("\n[DRY RUN] No reports generated.")
        return

    if not candidates:
        print("\nNo candidates found. Exiting.")
        return

    # Load hourly data
    print("\nLoading hourly data...")
    hourly_data = load_hourly_data(HOURLY_FILE)
    print(f"  Loaded hourly data for {len(hourly_data)} organizations")

    # Track results
    successful = []
    failed = []
    skipped = []

    print(f"\nGenerating scheduling reports...")
    print("-" * 60)

    for summary in candidates:
        customer_name = summary["account_name"]
        customer_hourly = hourly_data.get(customer_name, {})
        report_type = summary.get("report_type", "scheduling")

        # Create customer folder
        customer_dir = os.path.join(args.output_dir, customer_name)
        os.makedirs(customer_dir, exist_ok=True)

        type_label = "SCHEDULING" if report_type == "scheduling" else "CAPACITY"
        print(f"\n{customer_name} [{type_label}]:")
        print(f"  Status: {summary['capacity_status'].upper()}")
        print(f"  P99: {summary['p99_workers']:.1f} / Contracted: {summary['contracted_workers']}")
        print(f"  Utilization: {summary['billing_utilization_pct']:.0f}%")

        # Skip if no hourly data
        if not customer_hourly:
            print(f"  SKIPPED: No hourly data available")
            skipped.append(customer_name)
            continue

        try:
            if report_type == "underutilization":
                # Generate Capacity Analysis Report for under-utilized customers
                result = generate_underutilization_report(
                    customer_name=customer_name,
                    summary_data=summary,
                    hourly_data=customer_hourly,
                    output_dir=customer_dir,
                )

                if result.get("success"):
                    print(f"  SUCCESS: {os.path.basename(result['file_path'])}")
                    headroom = result.get("headroom_workers", 0)
                    print(f"    Headroom: {headroom:.1f} workers available ({result.get('headroom_pct', 0):.0f}% unused)")
                    successful.append(customer_name)
                else:
                    print(f"  ERROR: {result.get('error', 'Unknown error')}")
                    failed.append(customer_name)

            else:
                # Generate Scheduling Optimization Report for over-utilized customers
                connection_data = get_connection_data(
                    customer_name=customer_name,
                    hourly_data=customer_hourly,
                    use_airbyte_api=args.use_airbyte_api,
                    workspace_ids=workspace_ids,
                    jobs_limit=args.jobs_limit,
                )

                # Analyze job history for confidence if enabled
                job_history_analysis = None
                if args.use_airbyte_api and not args.skip_job_history and connection_data:
                    print(f"  Analyzing job history for confidence...")
                    peak_hours = identify_peak_hours(customer_hourly, top_n=3)
                    quiet_hours = identify_quiet_hours(customer_hourly, bottom_n=5)

                    # Mark connections at peak hours for verification
                    for conn in connection_data:
                        run_hour = conn.get("typical_run_hour")
                        if run_hour is not None and run_hour in peak_hours:
                            conn["recommended_for_rescheduling"] = True

                    job_history_analysis = fetch_and_analyze_job_history(
                        connections=connection_data,
                        peak_hours=peak_hours,
                        quiet_hours=quiet_hours,
                        current_p99=summary.get("p99_workers", 0),
                        jobs_per_connection=args.jobs_limit,
                    )

                    if job_history_analysis.get("success"):
                        print(f"    Job history: {job_history_analysis.get('total_jobs', 0)} jobs from {job_history_analysis.get('connections_analyzed', 0)} connections")
                        print(f"    Confidence: {job_history_analysis.get('confidence', 'low').upper()} ({job_history_analysis.get('confidence_score', 0)}%)")

                result = generate_scheduling_optimization_report(
                    customer_name=customer_name,
                    summary_data=summary,
                    hourly_data=customer_hourly,
                    connection_data=connection_data,
                    output_dir=customer_dir,
                    job_history_analysis=job_history_analysis,
                )

                if result.get("success"):
                    print(f"Generated: {result['file_path']}")
                    impact = result.get("impact", {})
                    confidence = impact.get("confidence", "low")
                    print(f"  SUCCESS: {os.path.basename(result['file_path'])}")
                    print(f"    Estimated impact: {impact.get('message', 'N/A')}")
                    print(f"    Confidence: {confidence.upper()}")
                    successful.append(customer_name)
                else:
                    print(f"  ERROR: {result.get('error', 'Unknown error')}")
                    failed.append(customer_name)

        except Exception as e:
            print(f"  EXCEPTION: {str(e)}")
            import traceback
            traceback.print_exc()
            failed.append(customer_name)

    # Summary
    print("\n" + "=" * 60)
    print("SCHEDULING REPORT GENERATION SUMMARY")
    print("=" * 60)
    print(f"Total candidates: {len(candidates)}")
    print(f"Successful: {len(successful)}")
    print(f"Skipped (no data): {len(skipped)}")
    print(f"Failed: {len(failed)}")

    if successful:
        print(f"\nSuccessfully generated for:")
        for name in successful:
            print(f"  - {name}")

    if failed:
        print(f"\nFailed organizations:")
        for name in failed:
            print(f"  - {name}")

    print(f"\nReports saved to: {args.output_dir}")


if __name__ == "__main__":
    main()
