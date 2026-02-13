#!/usr/bin/env python3
"""
Test Mode 3: Optimize Worker Usage

This script:
1. Loads or generates workspace analysis
2. Analyzes peak concurrency periods
3. Identifies job overlaps causing high concurrency
4. Recommends specific schedule changes
"""

import json
import time
from datetime import datetime
from analyze_org_workspaces import analyze_workspaces
from timeline_visualizer import generate_timeline_report, calculate_hourly_utilization
from optimize_worker_usage_fast import (
    analyze_peak_concurrency_fast,
    generate_fast_recommendations,
    calculate_fast_impact
)

def load_credentials():
    """Load credentials from env_vars.env file."""
    creds = {}
    with open('env_vars.env', 'r') as f:
        for line in f:
            line = line.strip()
            if ':' in line and not line.startswith('#'):
                key, value = line.split(':', 1)
                creds[key.strip()] = value.strip()
    return creds

def identify_peak_days_from_utilization(utilization_data, threshold_workers=1.5):
    """
    Identify days where worker usage exceeded threshold.

    Args:
        utilization_data: Output from calculate_hourly_utilization
        threshold_workers: Days with peak above this are considered "peak days"

    Returns:
        List of date strings for peak days
    """
    daily_hourly = utilization_data['daily_hourly']
    peak_days = []

    for date_str, hourly_data in daily_hourly.items():
        day_peak = max(hourly_data.values()) if hourly_data else 0
        if day_peak >= threshold_workers:
            peak_days.append(date_str)

    return sorted(peak_days)

if __name__ == "__main__":
    TEST_WORKSPACE = "b5286d57-6905-4996-9db5-192c93aec0ce"

    print("=" * 80)
    print("WORKER OPTIMIZER - MODE 3: OPTIMIZE WORKER USAGE")
    print("=" * 80)
    print(f"\nWorkspace: {TEST_WORKSPACE}")
    print(f"Plan Type: Enterprise\n")

    # Load credentials
    creds = load_credentials()

    # Check if we have recent analysis results
    analysis_file = f"workspace_analysis_{TEST_WORKSPACE[:8]}.json"

    try:
        print(f"📂 Looking for existing analysis: {analysis_file}")
        with open(analysis_file, 'r') as f:
            results = json.load(f)
        print("✅ Found recent analysis, using cached data\n")
    except FileNotFoundError:
        print("⚠️  No cached analysis found, running fresh analysis...\n")
        start_time = time.time()

        results = analyze_workspaces(
            workspace_ids=[TEST_WORKSPACE],
            client_id=creds["Client_ID"],
            client_secret=creds["Client_Secret"],
            jobs_limit=5,
            plan_type="enterprise"
        )

        elapsed = time.time() - start_time
        print(f"\n✅ Analysis complete in {elapsed:.1f} seconds\n")

        # Save for future use
        with open(analysis_file, 'w') as f:
            json.dump(results, f, indent=2, default=str)

    # Display current state
    print("=" * 80)
    print("📊 CURRENT STATE")
    print("=" * 80)
    worker_calc = results['worker_calculation']
    summary = results['summary']

    print(f"\nConnections: {summary['total_connections']}")
    print(f"Current Workers Required: {worker_calc['workers_required']}")
    print(f"Peak API Concurrent: {worker_calc.get('api_peak_concurrent', 0)}")
    print(f"Peak DB Concurrent: {worker_calc.get('db_peak_concurrent', 0)}\n")

    # Extract all jobs for timeline analysis
    all_jobs = []
    for workspace_result in results.get('workspaces', []):
        for conn in workspace_result.get('connections', []):
            for job in conn.get('jobs', []):
                all_jobs.append(job)

    if not all_jobs:
        print("❌ No job data available for optimization analysis")
        exit(1)

    print(f"Analyzing {len(all_jobs)} jobs across all connections...\n")

    # Calculate hourly utilization to identify peak days
    print("=" * 80)
    print("🔍 IDENTIFYING PEAK DAYS")
    print("=" * 80 + "\n")

    analysis_start = time.time()
    utilization_data = calculate_hourly_utilization(all_jobs, plan_type="enterprise")
    peak_days = identify_peak_days_from_utilization(utilization_data, threshold_workers=1.5)

    if not peak_days:
        print("✅ No peak days found! Workspace is already well-optimized.")
        print("   All days stay within 1 worker capacity.\n")
        print("=" * 80)
        print("🎯 RECOMMENDATION: No optimization needed")
        print("=" * 80)
        print("\nYour workspace is efficiently scheduled with minimal worker overlap.")
        exit(0)

    print(f"Found {len(peak_days)} days with elevated worker usage (>1.5 workers):\n")
    for day in peak_days[:10]:  # Show first 10
        print(f"  • {day}")
    if len(peak_days) > 10:
        print(f"  ... and {len(peak_days) - 10} more")
    print()

    # Analyze peak days - use fast algorithm and only most recent 3 days
    print("=" * 80)
    print("⚡ ANALYZING PEAK CONCURRENCY (Fast Mode)")
    print("=" * 80 + "\n")
    print(f"Analyzing most recent 3 peak days for optimization opportunities...\n")

    peak_days_analysis = []
    for peak_day in peak_days[-3:]:  # Only most recent 3 peak days
        print(f"Analyzing {peak_day}...")
        analysis = analyze_peak_concurrency_fast(results, peak_day)
        if analysis:
            peak_days_analysis.append(analysis)
            print(f"  • Peak: {analysis['peak_concurrent']} concurrent jobs at {analysis['peak_time']}")
        print()

    if not peak_days_analysis:
        print("⚠️  Could not analyze peak days - insufficient data")
        exit(1)

    # Generate optimization recommendations
    print("=" * 80)
    print("📋 OPTIMIZATION RECOMMENDATIONS")
    print("=" * 80 + "\n")

    recommendations = generate_fast_recommendations(peak_days_analysis, worker_calc['workers_required'])

    for rec in recommendations:
        status_icon = "✅" if rec['status'] == 'optimal' else "⚠️" if rec['status'] == 'needs_optimization' else "ℹ️"

        print(f"{status_icon} **{rec['date']}**: Peak {rec['peak_concurrent']} concurrent jobs")
        print(f"   Status: {rec['status'].upper()}")
        print(f"   Peak Time: {rec['peak_time']}")
        print(f"   Connections: {', '.join(rec['connections_at_peak'][:3])}")
        if len(rec['connections_at_peak']) > 3:
            print(f"                ... and {len(rec['connections_at_peak']) - 3} more")
        print(f"   💡 {rec['recommendation']}")
        print()

    # Calculate optimization impact
    print("=" * 80)
    print("📊 OPTIMIZATION IMPACT")
    print("=" * 80 + "\n")

    impact = calculate_fast_impact(peak_days_analysis, worker_calc['workers_required'])

    print(f"Current Allocation: {impact['current_workers']} workers")
    print(f"Max Peak Concurrent: {impact['max_peak_concurrent']} jobs")
    print(f"Optimal Workers: {impact['optimal_workers']} worker(s)")
    print(f"Days Needing Changes: {impact['days_needing_optimization']}")
    print(f"Potential Reduction: {impact['worker_reduction']} worker(s)")
    print(f"Cost Savings: {impact['cost_savings_percent']:.0f}%")
    print(f"Can Optimize: {'Yes' if impact['can_optimize'] else 'No'}\n")

    analysis_elapsed = time.time() - analysis_start
    print(f"⚡ Analysis completed in {analysis_elapsed:.2f} seconds\n")

    # Save detailed optimization results
    output_file = f"optimization_recommendations_{TEST_WORKSPACE[:8]}.json"
    output = {
        'workspace_id': TEST_WORKSPACE,
        'analysis_timestamp': datetime.utcnow().isoformat(),
        'analysis_duration_seconds': round(analysis_elapsed, 2),
        'current_state': {
            'workers_required': worker_calc['workers_required'],
            'total_connections': summary['total_connections'],
            'peak_api_concurrent': worker_calc.get('api_peak_concurrent', 0),
            'peak_db_concurrent': worker_calc.get('db_peak_concurrent', 0)
        },
        'peak_days_count': len(peak_days),
        'peak_days_analyzed': peak_days[-3:],  # Most recent 3
        'peak_days_analysis': peak_days_analysis,
        'recommendations': recommendations,
        'optimization_impact': impact
    }

    with open(output_file, 'w') as f:
        json.dump(output, f, indent=2, default=str)

    print("=" * 80)
    print(f"📁 Optimization analysis saved to: {output_file}")
    print("=" * 80)
