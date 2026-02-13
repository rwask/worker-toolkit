#!/usr/bin/env python3
"""
Mode 2B: OSS/Cloud User - Export Script

Script that OSS or Cloud users can run to export their workspace data
for worker estimation. This generates a JSON file they can share with sales.

USAGE:
  For OSS users:
    python3 mode2_oss_export_script.py --airbyte-url http://localhost:8000

  For Cloud users:
    python3 mode2_oss_export_script.py --cloud --workspace-id YOUR_WORKSPACE_ID
"""

import json
import argparse
from datetime import datetime
from collections import defaultdict
import requests


def fetch_oss_workspace_data(airbyte_url: str) -> dict:
    """
    Fetch workspace data from OSS Airbyte instance.

    Args:
        airbyte_url: Base URL of Airbyte OSS instance (e.g., http://localhost:8000)

    Returns:
        Dictionary with connection and sync frequency data
    """
    print(f"Connecting to Airbyte OSS at {airbyte_url}...")

    # OSS API endpoints
    api_url = f"{airbyte_url}/api/v1"

    try:
        # List connections
        response = requests.post(
            f"{api_url}/connections/list",
            json={"workspaceId": None},  # Gets all workspaces for the instance
            timeout=30
        )
        response.raise_for_status()
        connections = response.json().get("connections", [])

        print(f"Found {len(connections)} connections")

        # Analyze connections
        total_connections = len(connections)
        connector_types = defaultdict(int)
        schedule_types = defaultdict(int)

        for conn in connections:
            # Get source info
            source_id = conn.get("sourceId")
            # For OSS, we'd need to fetch source definition to classify
            # For simplicity, we'll ask the user to categorize

            # Get schedule
            schedule = conn.get("schedule", {})
            schedule_type = schedule.get("scheduleType", "manual")

            if schedule_type == "cron":
                schedule_types["cron"] += 1
            elif schedule_type == "basic":
                time_unit = schedule.get("basicSchedule", {}).get("timeUnit", "hours")
                units = schedule.get("basicSchedule", {}).get("units", 24)

                if time_unit == "minutes":
                    schedule_types["sub_hourly"] += 1
                elif time_unit == "hours" and units < 24:
                    schedule_types["hourly"] += 1
                else:
                    schedule_types["daily"] += 1
            else:
                schedule_types["manual"] += 1

        return {
            "source": "airbyte_oss",
            "export_timestamp": datetime.utcnow().isoformat(),
            "total_connections": total_connections,
            "schedule_breakdown": dict(schedule_types),
            "connections": [
                {
                    "connection_id": c.get("connectionId"),
                    "name": c.get("name"),
                    "status": c.get("status"),
                    "schedule_type": c.get("schedule", {}).get("scheduleType")
                }
                for c in connections
            ],
            "needs_manual_classification": True,
            "instructions": "Please classify your connectors as Database/File or API"
        }

    except Exception as e:
        print(f"❌ Error connecting to OSS instance: {e}")
        return None


def analyze_cloud_workspace(workspace_id: str, client_id: str, client_secret: str) -> dict:
    """
    Analyze Airbyte Cloud workspace (uses existing analysis code).

    Args:
        workspace_id: Cloud workspace ID
        client_id: Cloud API client ID
        client_secret: Cloud API client secret

    Returns:
        Dictionary with connection and sync frequency data
    """
    # Import our existing analyzer
    from analyze_org_workspaces import analyze_workspaces

    print(f"Analyzing Cloud workspace: {workspace_id}...")

    result = analyze_workspaces(
        workspace_ids=[workspace_id],
        client_id=client_id,
        client_secret=client_secret,
        jobs_limit=5,
        plan_type="pro"
    )

    summary = result['summary']
    worker_calc = result['worker_calculation']

    return {
        "source": "airbyte_cloud",
        "export_timestamp": datetime.utcnow().isoformat(),
        "workspace_id": workspace_id,
        "total_connections": summary['total_connections'],
        "api_connections": summary['api_connections'],
        "db_file_connections": summary['db_connections'],
        "workers_required": worker_calc['workers_required'],
        "peak_concurrency": {
            "api": worker_calc.get('api_peak_concurrent', 0),
            "db": worker_calc.get('db_peak_concurrent', 0)
        },
        "full_analysis": result
    }


def generate_export_json(data: dict, output_file: str = "airbyte_workspace_export.json"):
    """
    Generate JSON export file.

    Args:
        data: Workspace data dictionary
        output_file: Output filename
    """
    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2, default=str)

    print(f"\n✅ Export complete!")
    print(f"📁 File saved: {output_file}")
    print(f"\nShare this file with your Airbyte sales representative for worker estimation.")


def main():
    parser = argparse.ArgumentParser(
        description="Export Airbyte workspace data for worker estimation"
    )

    parser.add_argument(
        "--cloud",
        action="store_true",
        help="Export from Airbyte Cloud (requires --workspace-id)"
    )
    parser.add_argument(
        "--workspace-id",
        help="Cloud workspace ID (required if --cloud)"
    )
    parser.add_argument(
        "--airbyte-url",
        default="http://localhost:8000",
        help="OSS Airbyte URL (default: http://localhost:8000)"
    )
    parser.add_argument(
        "--output",
        default="airbyte_workspace_export.json",
        help="Output JSON filename"
    )

    args = parser.parse_args()

    print("\n" + "=" * 80)
    print("📤 AIRBYTE WORKSPACE EXPORT FOR WORKER ESTIMATION")
    print("=" * 80 + "\n")

    if args.cloud:
        if not args.workspace_id:
            print("❌ Error: --workspace-id required when using --cloud")
            return

        # Load credentials from env_vars.env if available
        try:
            creds = {}
            with open('env_vars.env', 'r') as f:
                for line in f:
                    line = line.strip()
                    if ':' in line and not line.startswith('#'):
                        key, value = line.split(':', 1)
                        creds[key.strip()] = value.strip()

            data = analyze_cloud_workspace(
                workspace_id=args.workspace_id,
                client_id=creds["Client_ID"],
                client_secret=creds["Client_Secret"]
            )
        except FileNotFoundError:
            print("❌ Error: env_vars.env file not found")
            print("Create env_vars.env with your Cloud API credentials:")
            print("  Client_ID: your-client-id")
            print("  Client_Secret: your-client-secret")
            return
        except Exception as e:
            print(f"❌ Error: {e}")
            return
    else:
        # OSS export
        data = fetch_oss_workspace_data(args.airbyte_url)

    if data:
        generate_export_json(data, args.output)
    else:
        print("❌ Export failed")


if __name__ == "__main__":
    main()
