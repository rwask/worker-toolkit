#!/usr/bin/env python3
"""
Generate Concurrency Report Workflow

This script is designed to be called from Claude Code with MCP tools.
It takes pre-fetched connection and job data and generates a comprehensive
worker concurrency analysis report.

Usage from Claude Code:
    1. Use PyAirbyte MCP tools to fetch connections:
       - mcp__pyairbyte__list_deployed_cloud_connections

    2. Use PyAirbyte MCP tools to fetch jobs for each connection:
       - mcp__pyairbyte__list_cloud_sync_jobs

    3. Call this script with the data as JSON files or via Python API

Standalone Usage:
    python generate_concurrency_report.py \\
        --org-id <org_id> \\
        --workspace-name <name> \\
        --connections-file connections.json \\
        --jobs-file jobs.json \\
        --days 10 \\
        --output-dir ./reports
"""

import os
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from worker_concurrency_analyzer import (
    analyze_workspace_concurrency,
    AnalysisResult,
    classify_connector
)


def load_json_file(filepath: str) -> dict:
    """Load JSON from file."""
    with open(filepath, 'r') as f:
        return json.load(f)


def format_report_summary(result: AnalysisResult) -> str:
    """Format a summary of the analysis for console output."""
    status = "OVER-UTILIZED" if result.utilization_pct > 100 else (
        "OPTIMAL" if result.utilization_pct > 70 else "UNDER-UTILIZED"
    )

    summary = f"""
================================================================================
                    WORKER CONCURRENCY ANALYSIS SUMMARY
================================================================================
Workspace: {result.workspace_name}
Organization ID: {result.org_id}
Report Date: {result.analysis_date.strftime('%Y-%m-%d %H:%M')}
Analysis Period: Last {result.analysis_period_days} days

--------------------------------------------------------------------------------
                              WORKER USAGE
--------------------------------------------------------------------------------
Contracted Workers:         {result.contracted_workers}
Workers Needed (formula):   {result.workers_needed:.1f}
Peak Concurrent Workers:    {result.peak_concurrent_workers:.1f}
Utilization:                {result.utilization_pct:.0f}%
Status:                     {status}

--------------------------------------------------------------------------------
                           CONNECTION BREAKDOWN
--------------------------------------------------------------------------------
Total Connections:          {result.total_connections}
Active Connections:         {result.active_connections}
  - API Connections:        {result.api_connections} (÷5 = {result.api_connections/5:.1f} workers)
  - Database Connections:   {result.db_connections} (÷2 = {result.db_connections/2:.1f} workers)

--------------------------------------------------------------------------------
                            JOB ANALYSIS
--------------------------------------------------------------------------------
Total Jobs Analyzed:        {len(result.jobs)}
Overlap Windows Found:      {len(result.overlap_windows)}
"""

    if result.peak_time:
        summary += f"Peak Time:                  {result.peak_time.strftime('%Y-%m-%d %H:%M UTC')}\n"

    # Top overlap windows
    if result.overlap_windows:
        summary += "\nTop 5 Overlap Windows by Worker Usage:\n"
        sorted_windows = sorted(result.overlap_windows, key=lambda w: w.workers_used, reverse=True)[:5]
        for i, w in enumerate(sorted_windows, 1):
            duration = (w.end_time - w.start_time).total_seconds() / 60
            summary += f"  {i}. {w.start_time.strftime('%m-%d %H:%M')} ({duration:.0f}min) - API:{w.api_count} DB:{w.db_count} = {w.workers_used:.1f} workers\n"

    summary += """
================================================================================
"""
    return summary


def generate_report_from_data(
    org_id: str,
    workspace_name: str,
    connections_data: list,
    jobs_data: dict,
    days: int = 10,
    contracted_workers: int = 1,
    output_dir: str = None
) -> AnalysisResult:
    """
    Generate concurrency report from pre-fetched data.

    This is the main entry point for the MCP workflow.

    Args:
        org_id: Organization ID
        workspace_name: Human-readable workspace name
        connections_data: List of connection dicts from Airbyte API
        jobs_data: Dict mapping connection_id to list of job dicts
        days: Number of days to analyze
        contracted_workers: Number of contracted workers
        output_dir: Directory for output files (optional)

    Returns:
        AnalysisResult with all analysis data
    """
    result = analyze_workspace_concurrency(
        org_id=org_id,
        workspace_name=workspace_name,
        days=days,
        contracted_workers=contracted_workers,
        connections_data=connections_data,
        jobs_data=jobs_data,
        output_dir=output_dir
    )

    # Print summary
    print(format_report_summary(result))

    return result


def main():
    """Main entry point for CLI usage."""
    parser = argparse.ArgumentParser(
        description='Generate worker concurrency analysis report',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    parser.add_argument('--org-id', required=True, help='Organization ID')
    parser.add_argument('--workspace-name', default='Workspace', help='Workspace name')
    parser.add_argument('--connections-file', required=True, help='JSON file with connections data')
    parser.add_argument('--jobs-file', required=True, help='JSON file with jobs data')
    parser.add_argument('--days', type=int, default=10, help='Days to analyze (default: 10)')
    parser.add_argument('--contracted-workers', type=int, default=1, help='Contracted workers (default: 1)')
    parser.add_argument('--output-dir', required=True, help='Output directory for reports')

    args = parser.parse_args()

    # Load data
    print(f"Loading connections from: {args.connections_file}")
    connections_data = load_json_file(args.connections_file)

    print(f"Loading jobs from: {args.jobs_file}")
    jobs_data = load_json_file(args.jobs_file)

    # Generate report
    result = generate_report_from_data(
        org_id=args.org_id,
        workspace_name=args.workspace_name,
        connections_data=connections_data,
        jobs_data=jobs_data,
        days=args.days,
        contracted_workers=args.contracted_workers,
        output_dir=args.output_dir
    )

    print(f"\nAnalysis complete!")
    print(f"Output directory: {args.output_dir}")


if __name__ == "__main__":
    main()
