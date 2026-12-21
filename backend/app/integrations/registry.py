from app.core.config import OperationsMode, Settings
from app.integrations.base import OperationsAdapter
from app.integrations.demo import DemoAdapter


def build_adapter(settings: Settings) -> OperationsAdapter:
    """Never falls back to the demo adapter: a missing integration stops the app starting."""
    if settings.operations_mode is OperationsMode.DEMO:
        return DemoAdapter()
    raise RuntimeError(
        f"OPERATIONS_MODE={settings.operations_mode} has no adapter; refusing to start"
    )
