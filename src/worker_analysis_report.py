#!/usr/bin/env python3
"""
Worker Analysis Report Generator

Generates polished PDF reports from job history analysis data.
Uses the same styling as other Airbyte reports for consistency.

Usage:
    from src.worker_analysis_report import generate_worker_analysis_report
    from src.job_history_cache import get_or_fetch_job_history

    data = get_or_fetch_job_history("Stuart")
    result = generate_worker_analysis_report(
        customer_name="Stuart",
        job_history_data=data,
        output_dir="FinalReports/Stuart"
    )
"""

import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT

# Import Airbyte brand colors
from src.metabase_report_generator import (
    AIRBYTE_BLUE_100, AIRBYTE_BLUE_200, AIRBYTE_BLUE_300, AIRBYTE_BLUE_700,
    AIRBYTE_INDIGO_500, AIRBYTE_INDIGO_700, AIRBYTE_INDIGO_800,
    AIRBYTE_PEACH_100, AIRBYTE_PEACH_150, AIRBYTE_PEACH_700,
    AIRBYTE_COOL_50, AIRBYTE_COOL_100, AIRBYTE_COOL_200, AIRBYTE_COOL_500,
    AIRBYTE_COOL_600, AIRBYTE_COOL_700,
    AIRBYTE_NEUTRAL_800,
    AIRBYTE_SUCCESS, AIRBYTE_WARNING, AIRBYTE_DANGER,
)


def generate_worker_analysis_report(
    customer_name: str,
    job_history_data: Dict[str, Any],
    output_dir: str = ".",
    contracted_workers: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Generate a worker analysis PDF report from job history data.

    Args:
        customer_name: Customer name for report header
        job_history_data: Output from analyze_customer_job_history() or get_or_fetch_job_history()
        output_dir: Directory to save the PDF report
        contracted_workers: Optional contracted worker count (for utilization comparison)

    Returns:
        Dict with file path and analysis summary
    """
    if not job_history_data.get("success", True):
        return {"success": False, "error": job_history_data.get("error", "Unknown error")}

    # Extract metrics
    total_pipelines = job_history_data.get("total_pipelines", 0)
    source_breakdown = job_history_data.get("source_type_breakdown", {})
    freq_breakdown = job_history_data.get("sync_frequency_breakdown", {})
    duration_stats = job_history_data.get("sync_duration_stats", {})
    job_stats = job_history_data.get("job_statistics", {})
    connections = job_history_data.get("connections", [])

    api_count = source_breakdown.get("api_sources", 0)
    db_count = source_breakdown.get("database_sources", 0)
    unknown_count = source_breakdown.get("unknown_sources", 0)

    # Calculate workers needed
    api_workers = api_count / 5
    db_workers = db_count / 2
    estimated_workers = api_workers + db_workers

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    # Generate filename
    safe_name = customer_name.replace(" ", "_").replace("/", "_")
    date_str = datetime.now().strftime("%Y%m%d")
    filename = f"{safe_name}_Worker_Analysis_Report_{date_str}.pdf"
    output_path = os.path.join(output_dir, filename)

    # Build PDF
    _build_worker_analysis_pdf(
        output_path=output_path,
        customer_name=customer_name,
        job_history_data=job_history_data,
        total_pipelines=total_pipelines,
        api_count=api_count,
        db_count=db_count,
        unknown_count=unknown_count,
        api_workers=api_workers,
        db_workers=db_workers,
        estimated_workers=estimated_workers,
        freq_breakdown=freq_breakdown,
        duration_stats=duration_stats,
        job_stats=job_stats,
        connections=connections,
        contracted_workers=contracted_workers,
    )

    return {
        "success": True,
        "file_path": output_path,
        "customer_name": customer_name,
        "total_pipelines": total_pipelines,
        "api_sources": api_count,
        "db_sources": db_count,
        "estimated_workers": round(estimated_workers, 1),
        "report_type": "worker_analysis",
    }


def _build_worker_analysis_pdf(
    output_path: str,
    customer_name: str,
    job_history_data: Dict[str, Any],
    total_pipelines: int,
    api_count: int,
    db_count: int,
    unknown_count: int,
    api_workers: float,
    db_workers: float,
    estimated_workers: float,
    freq_breakdown: Dict[str, int],
    duration_stats: Dict[str, float],
    job_stats: Dict[str, Any],
    connections: List[Dict[str, Any]],
    contracted_workers: Optional[int] = None,
):
    """Build the PDF report."""
    doc = SimpleDocTemplate(
        output_path,
        pagesize=letter,
        rightMargin=0.75*inch,
        leftMargin=0.75*inch,
        topMargin=0.75*inch,
        bottomMargin=0.75*inch
    )

    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=20,
        alignment=TA_CENTER,
        textColor=AIRBYTE_INDIGO_800
    )

    subtitle_style = ParagraphStyle(
        'Subtitle',
        parent=styles['Normal'],
        fontSize=12,
        alignment=TA_CENTER,
        spaceAfter=30,
        textColor=AIRBYTE_COOL_600
    )

    section_style = ParagraphStyle(
        'SectionHeader',
        parent=styles['Heading2'],
        fontSize=16,
        spaceBefore=20,
        spaceAfter=12,
        textColor=AIRBYTE_INDIGO_500
    )

    body_style = ParagraphStyle(
        'BodyText',
        parent=styles['Normal'],
        fontSize=11,
        spaceAfter=10,
        leading=14,
        textColor=AIRBYTE_NEUTRAL_800
    )

    note_style = ParagraphStyle(
        'NoteText',
        parent=styles['Normal'],
        fontSize=10,
        leading=13,
        textColor=AIRBYTE_COOL_700,
    )

    story = []

    # Title
    story.append(Paragraph(f"{customer_name} Data Worker Analysis", title_style))

    analysis_date = job_history_data.get("analysis_timestamp", datetime.now().isoformat())
    if isinstance(analysis_date, str) and "T" in analysis_date:
        analysis_date = analysis_date.split("T")[0]
    story.append(Paragraph(f"Analysis Date: {analysis_date}", subtitle_style))

    # Methodology Note
    story.append(Paragraph("How Worker Needs Are Calculated", section_style))
    methodology_text = """
    Worker requirements are calculated based on connection source types using Airbyte's capacity model:
    <br/><br/>
    <b>Formula:</b> (API Connections ÷ 5) + (Database Connections ÷ 2) = Workers Needed
    <br/><br/>
    This analysis examines actual job history to accurately classify sync frequencies,
    including externally orchestrated syncs (via Airflow, Dagster, etc.) that appear as "Manual" in Airbyte.
    """
    method_para = Paragraph(methodology_text, note_style)
    method_table = Table([[method_para]], colWidths=[6.3 * inch])
    method_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), AIRBYTE_BLUE_100),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('LEFTPADDING', (0, 0), (-1, -1), 15),
        ('RIGHTPADDING', (0, 0), (-1, -1), 15),
    ]))
    story.append(method_table)
    story.append(Spacer(1, 15))

    # Executive Summary
    story.append(Paragraph("Executive Summary", section_style))

    summary_text = f"""
    <b>Estimated Workers Needed: {estimated_workers:.1f}</b><br/><br/>
    Based on analysis of {total_pipelines} pipelines with {job_stats.get('total_jobs_analyzed', 0):,} job executions,
    this customer requires approximately <b>{int(round(estimated_workers))} workers</b> for their current workload.
    """

    summary_para = Paragraph(summary_text, body_style)
    summary_table = Table([[summary_para]], colWidths=[6.3 * inch])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), AIRBYTE_COOL_50),
        ('TOPPADDING', (0, 0), (-1, -1), 15),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
        ('LEFTPADDING', (0, 0), (-1, -1), 15),
        ('RIGHTPADDING', (0, 0), (-1, -1), 15),
        ('BOX', (0, 0), (-1, -1), 1, AIRBYTE_COOL_200),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 15))

    # Worker Calculation Table
    story.append(Paragraph("Worker Calculation Breakdown", section_style))

    calc_data = [
        ['Source Type', 'Count', 'Divisor', 'Workers'],
        ['API Connections', str(api_count), '÷ 5', f'{api_workers:.1f}'],
        ['Database Connections', str(db_count), '÷ 2', f'{db_workers:.1f}'],
        ['Unknown/Inactive', str(unknown_count), '—', '—'],
        ['', '', 'Total:', f'{estimated_workers:.1f}'],
    ]

    calc_table = Table(calc_data, colWidths=[2.5*inch, 1.2*inch, 1.2*inch, 1.4*inch])
    calc_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), AIRBYTE_INDIGO_500),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('BACKGROUND', (0, 1), (-1, -2), colors.white),
        ('BACKGROUND', (0, -1), (-1, -1), AIRBYTE_COOL_100),
        ('GRID', (0, 0), (-1, -1), 1, AIRBYTE_COOL_200),
    ]))
    story.append(calc_table)
    story.append(Spacer(1, 20))

    # Sync Frequency Distribution
    story.append(Paragraph("Sync Frequency Distribution", section_style))
    story.append(Paragraph(
        "Frequencies determined from actual job history intervals, not cron expressions. "
        "This accurately captures externally orchestrated syncs.",
        note_style
    ))
    story.append(Spacer(1, 10))

    freq_data = [
        ['Frequency', 'Count', 'Interval', 'Description'],
        ['Sub-hourly', str(freq_breakdown.get('sub_hourly', 0)), '< 45 min', 'High frequency syncs'],
        ['Hourly', str(freq_breakdown.get('hourly', 0)), '45 min - 6 hrs', 'Standard frequency'],
        ['Daily', str(freq_breakdown.get('daily', 0)), '> 6 hours', 'Low frequency syncs'],
    ]

    freq_table = Table(freq_data, colWidths=[1.5*inch, 1*inch, 1.3*inch, 2.5*inch])
    freq_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), AIRBYTE_BLUE_300),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, AIRBYTE_COOL_200),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, AIRBYTE_BLUE_100]),
    ]))
    story.append(freq_table)
    story.append(Spacer(1, 20))

    # Sync Duration Statistics
    story.append(Paragraph("Sync Duration Statistics", section_style))

    avg_dur = duration_stats.get('avg_sync_duration_minutes', 0)
    med_dur = duration_stats.get('median_sync_duration_minutes', 0)
    p90_dur = duration_stats.get('p90_sync_duration_minutes', 0)
    max_dur = duration_stats.get('max_sync_duration_minutes', 0)

    dur_data = [
        ['Metric', 'Duration'],
        ['Average', f'{avg_dur:.1f} minutes'],
        ['Median', f'{med_dur:.1f} minutes'],
        ['90th Percentile', f'{p90_dur:.1f} minutes'],
        ['Maximum', f'{max_dur:.1f} minutes'],
    ]

    dur_table = Table(dur_data, colWidths=[2.5*inch, 2*inch])
    dur_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), AIRBYTE_INDIGO_500),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, AIRBYTE_COOL_200),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, AIRBYTE_COOL_50]),
    ]))
    story.append(dur_table)
    story.append(Spacer(1, 20))

    # Analysis Details
    story.append(Paragraph("Analysis Details", section_style))

    org_id = job_history_data.get('organization_id', 'N/A')
    workspace_ids = job_history_data.get('workspace_ids', [])
    jobs_analyzed = job_stats.get('total_jobs_analyzed', 0)
    jobs_per_conn = job_stats.get('jobs_per_connection', 20)

    details_text = f"""
    <b>Organization ID:</b> {org_id}<br/>
    <b>Workspace(s):</b> {', '.join(workspace_ids) if workspace_ids else 'N/A'}<br/>
    <b>Jobs Analyzed:</b> {jobs_analyzed:,}<br/>
    <b>Jobs per Connection:</b> {jobs_per_conn}
    """
    story.append(Paragraph(details_text, body_style))

    # Page break for connections
    story.append(PageBreak())

    # Connection Details
    story.append(Paragraph("Connection Details", section_style))

    # Filter to active connections
    active_conns = [c for c in connections if c.get('jobs_fetched', 0) > 0]
    active_conns.sort(key=lambda x: x.get('avg_duration_minutes', 0), reverse=True)

    if active_conns:
        story.append(Paragraph(
            f"Showing {min(len(active_conns), 35)} of {len(active_conns)} active connections, sorted by duration.",
            note_style
        ))
        story.append(Spacer(1, 10))

        conn_header = ['Connection Name', 'Type', 'Freq', 'Duration']
        conn_data = [conn_header]

        for conn in active_conns[:35]:
            name = conn.get('connection_name', 'Unknown')
            if len(name) > 50:
                name = name[:47] + '...'
            conn_data.append([
                name,
                conn.get('source_type', 'UNK')[:6],
                conn.get('sync_frequency', 'daily')[:6],
                f"{conn.get('avg_duration_minutes', 0):.1f} min"
            ])

        conn_table = Table(conn_data, colWidths=[3.8*inch, 0.7*inch, 0.7*inch, 1.1*inch])
        conn_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), AIRBYTE_INDIGO_700),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('GRID', (0, 0), (-1, -1), 0.5, AIRBYTE_COOL_200),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, AIRBYTE_COOL_50]),
        ]))
        story.append(conn_table)

        if len(active_conns) > 35:
            story.append(Spacer(1, 10))
            story.append(Paragraph(
                f"...and {len(active_conns) - 35} additional active connections.",
                note_style
            ))
    else:
        story.append(Paragraph("No active connections with recent job history found.", body_style))

    # Build the document
    doc.build(story)
