#!/usr/bin/env python3
"""
Test analysis on a single workspace to debug issues.
"""

import json
import time
from analyze_org_workspaces import analyze_workspaces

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
    # Use the workspace we know has data
    TEST_WORKSPACE = "c0e5b294-2c71-475b-ae9c-6d70b36ff4f4"  # Data Platform [Prod] - Demo

    print("Testing with single workspace to debug...")
    print(f"Workspace: {TEST_WORKSPACE}\n")

    # Load credentials
    creds = load_credentials()

    start_time = time.time()

    try:
        results = analyze_workspaces(
            workspace_ids=[TEST_WORKSPACE],
            client_id=creds["Client_ID"],
            client_secret=creds["Client_Secret"],
            jobs_limit=20,  # Fetch last 20 jobs per connection (like analyze_connections.py)
            plan_type="enterprise",
            connection_limit=10  # Only process first 10 connections for testing
        )

        elapsed = time.time() - start_time

        print(f"\n{'='*80}")
        print(f"✅ ANALYSIS COMPLETE IN {elapsed:.1f} SECONDS")
        print(f"{'='*80}\n")

        # Save results
        output_file = "test_single_workspace_results.json"
        with open(output_file, 'w') as f:
            json.dump(results, f, indent=2)

        print(f"Results saved to: {output_file}\n")

        print("SUMMARY:")
        print(f"  Total Connections: {results['summary']['total_connections']}")
        print(f"  Connections with Jobs: {results['summary']['connections_with_jobs']}")
        print(f"  API Connections: {results['summary']['api_connections']}")
        print(f"  DB Connections: {results['summary']['db_connections']}")
        print(f"  Workers Required: {results['worker_calculation']['workers_required']}")

    except Exception as e:
        elapsed = time.time() - start_time
        print(f"\n❌ ERROR after {elapsed:.1f} seconds:")
        print(f"   {e}")
        import traceback
        traceback.print_exc()
