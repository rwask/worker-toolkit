"""
Data persistence and management for Worker analysis results.

Handles saving, loading, and tracking historical analysis data.

Supports two storage modes:
1. Legacy file-based storage (default)
2. Repository-based storage with optional cloud sync

Set WORKER_USE_REPOSITORY=true to enable repository mode.
"""

import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
try:
    from src import config
except ImportError:
    import config


# Check if repository mode is enabled
_USE_REPOSITORY = os.getenv("WORKER_USE_REPOSITORY", "false").lower() == "true"


class DataManager:
    """Manage persistence of worker analysis data."""

    def __init__(self):
        """Initialize data manager."""
        self.analyses_dir = config.ANALYSES_DIR
        self.customers_dir = config.CUSTOMERS_DIR
        self.benchmarks_dir = config.BENCHMARKS_DIR

    # -------------------------------------------------------------------------
    # Save Analysis Results
    # -------------------------------------------------------------------------

    def save_analysis(
        self,
        workspace_id: str,
        analysis_data: Dict[str, Any],
        analysis_type: str = "current_usage"
    ) -> str:
        """
        Save an analysis result to disk.

        Args:
            workspace_id: Workspace ID
            analysis_data: Analysis result dictionary
            analysis_type: Type of analysis ('current_usage', 'estimate', 'optimization')

        Returns:
            Path to saved file
        """
        # Create timestamped filename
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        filename = f"{analysis_type}_{workspace_id[:8]}_{timestamp}.json"
        filepath = os.path.join(self.analyses_dir, filename)

        # Add metadata
        analysis_data["_metadata"] = {
            "saved_at": datetime.utcnow().isoformat(),
            "analysis_type": analysis_type,
            "workspace_id": workspace_id
        }

        # Save to file
        with open(filepath, 'w') as f:
            json.dump(analysis_data, f, indent=2)

        # Also update customer history
        self._update_customer_history(workspace_id, filepath, analysis_type)

        return filepath

    def _update_customer_history(
        self,
        workspace_id: str,
        analysis_filepath: str,
        analysis_type: str
    ) -> None:
        """
        Update customer's historical analysis tracking.

        Args:
            workspace_id: Workspace ID
            analysis_filepath: Path to the saved analysis file
            analysis_type: Type of analysis
        """
        history_file = os.path.join(
            self.customers_dir,
            f"{workspace_id}_history.json"
        )

        # Load existing history or create new
        if os.path.exists(history_file):
            with open(history_file, 'r') as f:
                history = json.load(f)
        else:
            history = {
                "workspace_id": workspace_id,
                "analyses": []
            }

        # Add new analysis entry
        history["analyses"].append({
            "timestamp": datetime.utcnow().isoformat(),
            "type": analysis_type,
            "filepath": analysis_filepath
        })

        # Save updated history
        with open(history_file, 'w') as f:
            json.dump(history, f, indent=2)

    # -------------------------------------------------------------------------
    # Load Analysis Results
    # -------------------------------------------------------------------------

    def load_analysis(self, filepath: str) -> Dict[str, Any]:
        """
        Load an analysis from file.

        Args:
            filepath: Path to analysis file

        Returns:
            Analysis data dictionary
        """
        with open(filepath, 'r') as f:
            return json.load(f)

    def load_customer_history(self, workspace_id: str) -> Optional[Dict[str, Any]]:
        """
        Load customer's analysis history.

        Args:
            workspace_id: Workspace ID

        Returns:
            History dictionary or None if not found
        """
        history_file = os.path.join(
            self.customers_dir,
            f"{workspace_id}_history.json"
        )

        if not os.path.exists(history_file):
            return None

        with open(history_file, 'r') as f:
            return json.load(f)

    def get_latest_analysis(
        self,
        workspace_id: str,
        analysis_type: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Get the most recent analysis for a workspace.

        Args:
            workspace_id: Workspace ID
            analysis_type: Optional filter by analysis type

        Returns:
            Latest analysis data or None
        """
        history = self.load_customer_history(workspace_id)
        if not history or not history.get("analyses"):
            return None

        # Filter by type if specified
        analyses = history["analyses"]
        if analysis_type:
            analyses = [a for a in analyses if a["type"] == analysis_type]

        if not analyses:
            return None

        # Get most recent
        latest = analyses[-1]
        return self.load_analysis(latest["filepath"])

    # -------------------------------------------------------------------------
    # Historical Comparison
    # -------------------------------------------------------------------------

    def compare_with_previous(
        self,
        workspace_id: str,
        current_analysis: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Compare current analysis with previous analysis.

        Args:
            workspace_id: Workspace ID
            current_analysis: Current analysis result

        Returns:
            Comparison dictionary or None if no previous analysis
        """
        previous = self.get_latest_analysis(workspace_id)
        if not previous:
            return None

        # Extract key metrics for comparison
        current_workers = current_analysis.get("worker_calculation", {}).get("workers_required", 0)
        previous_workers = previous.get("worker_calculation", {}).get("workers_required", 0)

        current_connections = current_analysis.get("total_connections", 0)
        previous_connections = previous.get("total_connections", 0)

        return {
            "has_previous": True,
            "previous_analysis_date": previous.get("analysis_timestamp"),
            "workers": {
                "current": current_workers,
                "previous": previous_workers,
                "change": current_workers - previous_workers,
                "percent_change": self._calculate_percent_change(previous_workers, current_workers)
            },
            "connections": {
                "current": current_connections,
                "previous": previous_connections,
                "change": current_connections - previous_connections,
                "percent_change": self._calculate_percent_change(previous_connections, current_connections)
            }
        }

    def _calculate_percent_change(self, old_value: float, new_value: float) -> float:
        """Calculate percentage change."""
        if old_value == 0:
            return 0.0
        return round(((new_value - old_value) / old_value) * 100, 2)

    # -------------------------------------------------------------------------
    # List and Search
    # -------------------------------------------------------------------------

    def list_analyses(
        self,
        workspace_id: Optional[str] = None,
        analysis_type: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        List recent analyses.

        Args:
            workspace_id: Optional filter by workspace
            analysis_type: Optional filter by type
            limit: Maximum number to return

        Returns:
            List of analysis summaries
        """
        if workspace_id:
            # Load from customer history
            history = self.load_customer_history(workspace_id)
            if not history:
                return []

            analyses = history.get("analyses", [])
            if analysis_type:
                analyses = [a for a in analyses if a["type"] == analysis_type]

            # Return most recent first
            return analyses[-limit:][::-1]

        # List all analyses
        files = os.listdir(self.analyses_dir)
        json_files = [f for f in files if f.endswith('.json')]

        # Sort by filename (which includes timestamp)
        json_files.sort(reverse=True)

        results = []
        for filename in json_files[:limit]:
            filepath = os.path.join(self.analyses_dir, filename)
            try:
                with open(filepath, 'r') as f:
                    data = json.load(f)
                    metadata = data.get("_metadata", {})
                    results.append({
                        "filename": filename,
                        "workspace_id": metadata.get("workspace_id"),
                        "type": metadata.get("analysis_type"),
                        "timestamp": metadata.get("saved_at"),
                        "filepath": filepath
                    })
            except Exception:
                continue

        return results


# --------------------------------------------------------------------------
# Singleton instance
# --------------------------------------------------------------------------
_data_manager_instance = None


def get_data_manager() -> DataManager:
    """Get the singleton data manager instance."""
    global _data_manager_instance
    if _data_manager_instance is None:
        _data_manager_instance = DataManager()
    return _data_manager_instance


# --------------------------------------------------------------------------
# Convenience functions
# --------------------------------------------------------------------------

def save_analysis(
    workspace_id: str,
    analysis_data: Dict[str, Any],
    analysis_type: str = "current_usage"
) -> str:
    """Save an analysis result."""
    return get_data_manager().save_analysis(workspace_id, analysis_data, analysis_type)


def load_latest_analysis(
    workspace_id: str,
    analysis_type: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Load the most recent analysis for a workspace."""
    return get_data_manager().get_latest_analysis(workspace_id, analysis_type)


# --------------------------------------------------------------------------
# Repository Integration (Optional)
# --------------------------------------------------------------------------

def save_to_repository(
    workspace_ids: List[str],
    plan_type: str,
    analysis_result: Dict[str, Any],
    entity_name: Optional[str] = None,
    organization_id: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Save analysis to the centralized repository.

    This is an optional method for teams using the repository system.
    Requires: pip install python-slugify boto3

    Args:
        workspace_ids: List of workspace IDs analyzed
        plan_type: Customer plan type
        analysis_result: Full analysis result
        entity_name: Customer/prospect name (required for new entities)
        organization_id: Airbyte organization ID (if known)

    Returns:
        Tuple of (entity_slug, analysis_id)

    Example:
        entity, analysis = save_to_repository(
            workspace_ids=["ws-123"],
            plan_type="pro",
            analysis_result=result,
            entity_name="ACME Corp",
            organization_id="org-456"
        )
    """
    try:
        from src.repository.integrations import save_current_usage_analysis
    except ImportError:
        try:
            from repository.integrations import save_current_usage_analysis
        except ImportError:
            raise ImportError(
                "Repository module not available. "
                "Make sure python-slugify is installed: pip install python-slugify"
            )

    return save_current_usage_analysis(
        workspace_ids=workspace_ids,
        plan_type=plan_type,
        analysis_result=analysis_result,
        entity_name=entity_name,
        organization_id=organization_id,
    )


def get_repository_manager():
    """
    Get the repository manager for advanced operations.

    Returns:
        RepositoryManager instance

    Example:
        repo = get_repository_manager()
        entities = repo.list_entities(entity_type="customer")
        for entity in entities:
            print(f"{entity.display_name}: {entity.plan}")
    """
    try:
        from src.repository import get_repository
    except ImportError:
        try:
            from repository import get_repository
        except ImportError:
            raise ImportError(
                "Repository module not available. "
                "Make sure python-slugify is installed: pip install python-slugify"
            )

    return get_repository()
