import pytest
from app.core.config import Settings
from pydantic import ValidationError


def test_api_configuration_rejects_nonlocal_bind_and_invalid_limits() -> None:
    with pytest.raises(ValidationError):
        Settings(host="0.0.0.0", _env_file=None)
    with pytest.raises(ValidationError):
        Settings(port=70000, _env_file=None)
    with pytest.raises(ValidationError):
        Settings(max_upload_mb=0, _env_file=None)
    with pytest.raises(ValidationError):
        Settings(web_origin="https://example.com", _env_file=None)
