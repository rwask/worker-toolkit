#!/usr/bin/env python3
"""
Full test of Worker Optimizer - Mode 1 with Timeline View
"""

import json
import time
from analyze_org_workspaces import analyze_workspaces
from timeline_visualizer import generate_timeline_report

# Load credentials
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

if __name__ == "__main__":
    # Workspace to test
    TEST_WORKSPACE = "b5286d57-6905-4996-9db5-192c93aec0ce"

    print("=" * 80)
    print("WORKER OPTIMIZER - MODE 1: CALCULATE CURRENT USAGE")
    print("=" * 80)
    print(f"\nWorkspace: {TEST_WORKSPACE}")
    print(f"Plan Type: Enterprise")
    print(f"Jobs per connection: 5 (fast analysis)\n")

    # Load credentials
    creds = load_credentials()

    start_time = time.time()

    try:
        print("Fetching connections and job history...")
        results = analyze_workspaces(
            workspace_ids=[TEST_WORKSPACE],
            client_id=creds["Client_ID"],
            client_secret=creds["Client_Secret"],
            jobs_limit=5,  # Fast analysis
            plan_type="enterprise"
        )

        elapsed = time.time() - start_time

        print(f"\n✅ Analysis complete in {elapsed:.1f} seconds\n")

        # Display Executive Summary
        print("=" * 80)
        print("EXECUTIVE SUMMARY")
        print("=" * 80)
        summary = results['summary']
        worker_calc = results['worker_calculation']

        print(f"\n📊 Connections Analyzed:")
        print(f"  • Total connections: {summary['total_connections']}")
        print(f"  • Connections with jobs: {summary['connections_with_jobs']}")
        print(f"  • API connections: {summary['api_connections']}")
        print(f"  • Database connections: {summary['db_connections']}")
        print(f"  • Unknown classification: {summary['unknown_connections']}")

        print(f"\n⚙️  Worker Requirements:")
        print(f"  • Workers required: {worker_calc['workers_required']}")
        print(f"  • Peak API concurrent: {worker_calc.get('api_peak_concurrent', 0)}")
        print(f"  • Peak DB concurrent: {worker_calc.get('db_peak_concurrent', 0)}")

        # Generate Timeline View
        print(f"\n{'=' * 80}")
        print("TIMELINE HEATMAP VIEW")
        print("=" * 80)
        print()

        # Extract jobs for timeline
        all_jobs = []
        for workspace_result in results.get('workspaces', []):
            for conn in workspace_result.get('connections', []):
                for job in conn.get('jobs', []):
                    all_jobs.append(job)

        if all_jobs:
            timeline_report = generate_timeline_report(all_jobs, plan_type="enterprise", max_days=5)
            print(timeline_report)
        else:
            print("No jobs data available for timeline visualization.")

        # Save results
        output_file = f"workspace_analysis_{TEST_WORKSPACE[:8]}.json"
        with open(output_file, 'w') as f:
            json.dump(results, f, indent=2, default=str)

        print(f"\n\n{'=' * 80}")
        print(f"📁 Full analysis saved to: {output_file}")
        print("=" * 80)

    except Exception as e:
        elapsed = time.time() - start_time
        print(f"\n❌ ERROR after {elapsed:.1f} seconds:")
        print(f"   {e}")
        import traceback
        traceback.print_exc()
