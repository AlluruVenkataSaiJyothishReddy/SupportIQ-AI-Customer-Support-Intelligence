from app.core.config import OperationsMode, Settings
from app.integrations.base import OperationsAdapter
from app.integrations.demo import DemoAdapter
from app.integrations.sandbox import SandboxAdapter


def build_adapter(settings: Settings) -> OperationsAdapter:
    """Never falls back to another mode: anything missing stops the app starting."""
    match settings.operations_mode:
        case OperationsMode.DEMO:
            return DemoAdapter()
        case OperationsMode.SANDBOX:
            if settings.sandbox_base_url is None or settings.sandbox_api_key is None:
                raise RuntimeError(
                    "OPERATIONS_MODE=sandbox needs SANDBOX_BASE_URL and SANDBOX_API_KEY; "
                    "refusing to start"
                )
            return SandboxAdapter(
                base_url=str(settings.sandbox_base_url),
                api_key=settings.sandbox_api_key.get_secret_value(),
                timeout_seconds=settings.operations_timeout_seconds,
            )
        case _:
            raise RuntimeError(
                f"OPERATIONS_MODE={settings.operations_mode} has no adapter; refusing to start. "
                "See docs/business-operations.md for what a production integration needs."
            )
