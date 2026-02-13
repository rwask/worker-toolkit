"""
Report generation for worker analysis results.

Generates formatted markdown reports for different analysis types.
"""

from typing import Dict, Any, Optional
from datetime import datetime


class ReportGenerator:
    """Generate formatted reports from analysis data."""

    def generate_current_usage_report(
        self,
        analysis_data: Dict[str, Any],
        comparison_data: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Generate a report for current usage analysis.

        Args:
            analysis_data: Analysis result data
            comparison_data: Optional comparison with previous analysis

        Returns:
            Formatted markdown report
        """
        report = []
        report.append("# Airbyte Data Worker Usage Report")
        report.append("")
        report.append(f"**Workspace ID**: `{analysis_data.get('workspace_id', 'N/A')}`")
        report.append(f"**Analysis Date**: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
        report.append(f"**Plan Type**: {analysis_data.get('worker_calculation', {}).get('plan_type', 'N/A')}")
        report.append("")

        # Summary
        report.append("## Summary")
        report.append("")
        worker_calc = analysis_data.get("worker_calculation", {})
        report.append(f"**Workers Required**: **{worker_calc.get('workers_required', 0)}** {worker_calc.get('worker_type', 'Data Workers')}")
        report.append(f"**Total Connections**: {analysis_data.get('total_connections', 0)}")
        conn_breakdown = analysis_data.get("connections_breakdown", {})
        report.append(f"- API Connections: {conn_breakdown.get('api_connections', 0)}")
        report.append(f"- Database Connections: {conn_breakdown.get('database_connections', 0)}")
        report.append("")

        # Peak Concurrency
        report.append("## Peak Concurrency Analysis")
        report.append("")
        concurrency = analysis_data.get("concurrency_analysis", {})
        report.append(f"- **99th Percentile API Concurrency**: {concurrency.get('p99_concurrent_api', 0)}")
        report.append(f"- **99th Percentile DB Concurrency**: {concurrency.get('p99_concurrent_db', 0)}")
        report.append(f"- **Maximum Observed Concurrent Jobs**: {concurrency.get('max_observed_concurrent', 0)}")
        report.append("")

        # Capacity Calculation
        report.append("## Capacity Calculation")
        report.append("")
        capacity = worker_calc.get("capacity_calculation", {})
        details = worker_calc.get("calculation_details", {})
        report.append(f"- API Capacity Units: {capacity.get('api_capacity_units', 0)} (÷ {details.get('api_connections_per_worker', 5)})")
        report.append(f"- DB Capacity Units: {capacity.get('db_capacity_units', 0)} (÷ {details.get('db_connections_per_worker', 2)})")
        report.append(f"- **Total Capacity Units**: {capacity.get('total_capacity_units', 0)}")
        report.append("")

        # Historical Comparison
        if comparison_data and comparison_data.get("has_previous"):
            report.append("## Comparison with Previous Analysis")
            report.append("")
            report.append(f"**Previous Analysis**: {comparison_data.get('previous_analysis_date', 'N/A')}")
            report.append("")

            workers_comp = comparison_data.get("workers", {})
            report.append(f"- Workers: {workers_comp.get('previous', 0)} → {workers_comp.get('current', 0)} ({workers_comp.get('change', 0):+d}, {workers_comp.get('percent_change', 0):+.1f}%)")

            conn_comp = comparison_data.get("connections", {})
            report.append(f"- Connections: {conn_comp.get('previous', 0)} → {conn_comp.get('current', 0)} ({conn_comp.get('change', 0):+d}, {conn_comp.get('percent_change', 0):+.1f}%)")
            report.append("")

        # Peak Times
        if "time_of_day_patterns" in analysis_data:
            patterns = analysis_data["time_of_day_patterns"]
            if patterns.get("peak_hours"):
                report.append("## Peak Usage Times (UTC)")
                report.append("")
                for peak in patterns["peak_hours"][:5]:
                    report.append(f"- Hour {peak['hour']:02d}:00 - {peak['job_count']} jobs")
                report.append("")

        return "\n".join(report)

    def generate_estimate_report(self, calculation_data: Dict[str, Any]) -> str:
        """
        Generate a report for prospect estimation.

        Args:
            calculation_data: Worker calculation result

        Returns:
            Formatted markdown report
        """
        report = []
        report.append("# Airbyte Data Worker Estimate")
        report.append("")
        report.append(f"**Plan Type**: {calculation_data.get('plan_type', 'N/A')}")
        report.append(f"**Estimate Date**: {datetime.utcnow().strftime('%Y-%m-%d')}")
        report.append("")

        # Summary
        report.append("## Recommended Allocation")
        report.append("")
        report.append(f"**{calculation_data.get('workers_required', 0)}** {calculation_data.get('worker_type', 'Data Workers')}")
        report.append("")

        # Input Parameters
        report.append("## Assumptions")
        report.append("")
        params = calculation_data.get("input_parameters", {})
        report.append(f"- Total Connections: {params.get('total_connections', 0)}")
        report.append(f"- Connection Types:")
        report.append(f"  - API: {params.get('api_percent', 0):.0f}%")
        report.append(f"  - Database: {params.get('db_percent', 0):.0f}%")
        report.append(f"- Sync Frequencies:")
        report.append(f"  - Sub-hourly: {params.get('sub_hourly_percent', 0):.0f}%")
        report.append(f"  - Hourly: {params.get('hourly_percent', 0):.0f}%")
        report.append(f"  - Daily: {params.get('daily_percent', 0):.0f}%")
        report.append(f"- Average Sync Duration: {params.get('sync_duration_minutes', 0)} minutes")
        report.append("")

        # Expected Concurrency
        report.append("## Expected Concurrency")
        report.append("")
        concurrency = calculation_data.get("expected_concurrency", {})
        report.append(f"- API Connections: {concurrency.get('api_concurrent', 0):.1f} concurrent")
        report.append(f"- Database Connections: {concurrency.get('db_concurrent', 0):.1f} concurrent")
        report.append(f"- **Total**: {concurrency.get('total_concurrent', 0):.1f} concurrent")
        report.append("")

        return "\n".join(report)

    def generate_optimization_report(
        self,
        current_analysis: Dict[str, Any],
        recommendations: list,
        projected_savings: Dict[str, Any]
    ) -> str:
        """
        Generate an optimization report.

        Args:
            current_analysis: Current usage analysis
            recommendations: List of optimization recommendations
            projected_savings: Projected worker savings

        Returns:
            Formatted markdown report
        """
        report = []
        report.append("# Airbyte Worker Optimization Report")
        report.append("")
        report.append(f"**Workspace ID**: `{current_analysis.get('workspace_id', 'N/A')}`")
        report.append(f"**Report Date**: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
        report.append("")

        # Current State
        report.append("## Current State")
        report.append("")
        worker_calc = current_analysis.get("worker_calculation", {})
        report.append(f"- Current Workers: {worker_calc.get('workers_required', 0)}")
        report.append(f"- Total Connections: {current_analysis.get('total_connections', 0)}")
        report.append("")

        # Optimization Potential
        report.append("## Optimization Potential")
        report.append("")
        report.append(f"- **Projected Workers After Optimization**: {projected_savings.get('projected_workers', 0)}")
        report.append(f"- **Worker Reduction**: {projected_savings.get('worker_reduction', 0)}")
        report.append(f"- **Estimated Savings**: {projected_savings.get('percent_reduction', 0):.1f}%")
        report.append("")

        # Recommendations
        report.append("## Recommendations")
        report.append("")
        report.append(f"Found {len(recommendations)} optimization opportunities:")
        report.append("")

        for i, rec in enumerate(recommendations[:10], 1):
            report.append(f"### {i}. {rec.get('connection_name', 'Unknown')}")
            report.append("")
            report.append(f"**Priority**: {rec.get('impact', {}).get('priority', 'medium').upper()}")
            report.append(f"**Current Schedule**: `{rec.get('current_schedule', 'N/A')}`")
            report.append(f"**Recommended Schedule**: `{rec.get('recommended_schedule', 'N/A')}`")
            report.append(f"**Reason**: {rec.get('reason', 'N/A')}")
            report.append("")

        return "\n".join(report)


# --------------------------------------------------------------------------
# Convenience functions
# --------------------------------------------------------------------------

def generate_current_usage_report(
    analysis_data: Dict[str, Any],
    comparison_data: Optional[Dict[str, Any]] = None
) -> str:
    """Generate current usage report."""
    generator = ReportGenerator()
    return generator.generate_current_usage_report(analysis_data, comparison_data)


def generate_estimate_report(calculation_data: Dict[str, Any]) -> str:
    """Generate estimate report."""
    generator = ReportGenerator()
    return generator.generate_estimate_report(calculation_data)


def generate_optimization_report(
    current_analysis: Dict[str, Any],
    recommendations: list,
    projected_savings: Dict[str, Any]
) -> str:
    """Generate optimization report."""
    generator = ReportGenerator()
    return generator.generate_optimization_report(
        current_analysis,
        recommendations,
        projected_savings
    )
