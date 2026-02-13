#!/usr/bin/env python3
"""
Test all three Mode 2 sub-modes for prospect worker estimation.

This demonstrates:
- Mode 2A: New prospect questionnaire
- Mode 2B: Cloud user analysis
- Mode 2C: Custom quick estimate
"""

import json
from mode2_prospect_questionnaire import estimate_from_questionnaire
from mode2_custom_estimate import quick_estimate


def test_mode_2a():
    """
    Test Mode 2A: New Prospect Questionnaire

    Example: SaaS company with 50 connections, mostly APIs, frequent syncs
    """
    print("\n" + "=" * 80)
    print("TEST: MODE 2A - NEW PROSPECT QUESTIONNAIRE")
    print("=" * 80)
    print("\nScenario: SaaS company with CRM, marketing, and product analytics data")
    print("Expected: 50 connections, 40% DB, 60% API, frequent hourly syncs\n")

    result = estimate_from_questionnaire(
        total_connections=50,
        db_file_percent=40,
        api_percent=60,
        sub_hourly_percent=10,
        hourly_percent=60,
        daily_percent=30,
        plan_type="enterprise",
        sync_duration_minutes=8,
        maintenance_window_hours=6
    )

    return result


def test_mode_2b_cloud():
    """
    Test Mode 2B: Cloud User Analysis

    Uses actual workspace analysis
    """
    print("\n" + "=" * 80)
    print("TEST: MODE 2B - CLOUD USER ANALYSIS")
    print("=" * 80)
    print("\nScenario: Prospect currently using Airbyte Cloud")
    print("Using test workspace: b5286d57-6905-4996-9db5-192c93aec0ce\n")

    from analyze_org_workspaces import analyze_workspaces

    # Load credentials
    creds = {}
    with open('env_vars.env', 'r') as f:
        for line in f:
            line = line.strip()
            if ':' in line and not line.startswith('#'):
                key, value = line.split(':', 1)
                creds[key.strip()] = value.strip()

    # Run analysis
    result = analyze_workspaces(
        workspace_ids=["b5286d57-6905-4996-9db5-192c93aec0ce"],
        client_id=creds["Client_ID"],
        client_secret=creds["Client_Secret"],
        jobs_limit=5,
        plan_type="enterprise"
    )

    summary = result['summary']
    worker_calc = result['worker_calculation']

    print("\n" + "=" * 80)
    print("📊 CLOUD WORKSPACE RESULTS")
    print("=" * 80 + "\n")

    print(f"Total Connections: {summary['total_connections']}")
    print(f"API Connections: {summary['api_connections']}")
    print(f"DB/File Connections: {summary['db_connections']}")
    print(f"\n🎯 Workers Required: {worker_calc['workers_required']} Enterprise Data Workers\n")

    return {
        'mode': '2B_cloud',
        'workers_required': worker_calc['workers_required'],
        'connections': summary['total_connections']
    }


def test_mode_2c():
    """
    Test Mode 2C: Custom Quick Estimate

    Example: E-commerce company, ballpark estimate
    """
    print("\n" + "=" * 80)
    print("TEST: MODE 2C - CUSTOM QUICK ESTIMATE")
    print("=" * 80)
    print("\nScenario: E-commerce company, early sales conversation")
    print("Expected: Medium size (25-100 connections), mostly API, frequent syncs\n")

    result = quick_estimate(
        description="E-commerce: Shopify, payment gateways, inventory, analytics",
        connection_count_range="medium",
        connector_mix="mostly_api",
        sync_frequency="frequent",
        plan_type="enterprise"
    )

    return result


def main():
    print("\n" + "=" * 80)
    print("🧪 MODE 2 COMPREHENSIVE TEST - ALL SUB-MODES")
    print("=" * 80)
    print("\nTesting all three Mode 2 sub-modes for different prospect scenarios...\n")

    results = {}

    # Test Mode 2A
    try:
        print("\n" + "▶ Testing Mode 2A: New Prospect Questionnaire")
        results['mode_2a'] = test_mode_2a()
        print("✅ Mode 2A test complete\n")
    except Exception as e:
        print(f"❌ Mode 2A test failed: {e}\n")
        results['mode_2a'] = {'error': str(e)}

    # Test Mode 2B
    try:
        print("\n" + "▶ Testing Mode 2B: Cloud User Analysis")
        results['mode_2b'] = test_mode_2b_cloud()
        print("✅ Mode 2B test complete\n")
    except Exception as e:
        print(f"❌ Mode 2B test failed: {e}\n")
        results['mode_2b'] = {'error': str(e)}

    # Test Mode 2C
    try:
        print("\n" + "▶ Testing Mode 2C: Custom Quick Estimate")
        results['mode_2c'] = test_mode_2c()
        print("✅ Mode 2C test complete\n")
    except Exception as e:
        print(f"❌ Mode 2C test failed: {e}\n")
        results['mode_2c'] = {'error': str(e)}

    # Summary
    print("\n" + "=" * 80)
    print("📋 TEST SUMMARY")
    print("=" * 80 + "\n")

    for mode, result in results.items():
        if 'error' in result:
            print(f"❌ {mode.upper()}: FAILED - {result['error']}")
        else:
            workers = result.get('workers_required', result.get('estimates', {}).get('mid', {}).get('workers', '?'))
            print(f"✅ {mode.upper()}: SUCCESS - {workers} workers recommended")

    # Save all results
    output_file = "mode2_test_results.json"
    with open(output_file, 'w') as f:
        json.dump(results, f, indent=2, default=str)

    print(f"\n📁 All results saved to: {output_file}\n")

    print("=" * 80)
    print("🎉 MODE 2 TEST SUITE COMPLETE")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    main()
