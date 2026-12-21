import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.integrations.registry import build_adapter

GOOD = {
    "database_url": "postgresql+psycopg://localhost/x",
    "jwt_secret": "j" * 40,
    "approval_signing_key": "a" * 40,
}


def make(**changes):
    return Settings(_env_file=None, **(GOOD | changes))


@pytest.mark.parametrize(
    "changes",
    [
        {"jwt_secret": ""},
        {"jwt_secret": "short"},
        {"approval_signing_key": "short"},
        {"jwt_secret": "s" * 40, "approval_signing_key": "s" * 40},
        {"operations_mode": "live"},
    ],
)
def test_unsafe_settings_stop_startup(changes):
    with pytest.raises(ValidationError):
        make(**changes)


def test_missing_secrets_stop_startup(monkeypatch):
    for name in GOOD:
        monkeypatch.delenv(name.upper(), raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_startup_errors_do_not_print_secrets():
    with pytest.raises(ValidationError) as error:
        make(jwt_secret="hunter2-too-short")
    assert "hunter2" not in str(error.value)


@pytest.mark.parametrize("mode", ["sandbox", "production"])
def test_real_modes_never_fall_back_to_demo(mode):
    with pytest.raises(RuntimeError, match="refusing to start"):
        build_adapter(make(operations_mode=mode))
