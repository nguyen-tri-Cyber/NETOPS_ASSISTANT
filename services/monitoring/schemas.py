from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from shared.target_classification import TargetCategory, TargetKind, category_for_kind, legacy_kind


class DeviceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9 _.-]*$")
    host: str = Field(min_length=1, max_length=253)
    service_type: Literal["icmp", "dns", "tcp", "http", "https", "tls"]
    target_scope: Literal["network", "public_web"] = "network"
    target_category: TargetCategory | None = None
    target_kind: TargetKind | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    path: str = Field(default="/", min_length=1, max_length=256)
    interval_seconds: int = Field(default=60, ge=5, le=86400)
    timeout_seconds: float = Field(default=3.0, ge=0.2, le=20, allow_inf_nan=False)
    enabled: bool = True
    authorized: bool = False

    @model_validator(mode="after")
    def validate_target(self):
        from services.mcp_tools.security import validate_host_syntax
        validate_host_syntax(self.host)
        kind = self.target_kind or (legacy_kind(self.service_type) if self.target_category is None
                                   else 'network_device' if self.target_category == 'infrastructure' else 'other_service')
        category = self.target_category or category_for_kind(kind)
        if category_for_kind(kind) != category:
            raise ValueError('Loại mục tiêu không thuộc phân hệ đã chọn.')
        # Keep model_fields_set intact: old PUT clients must not overwrite business classification.
        object.__setattr__(self, 'target_kind', kind)
        object.__setattr__(self, 'target_category', category)
        if self.target_scope == "public_web" and self.service_type not in ("http", "https", "tls"):
            raise ValueError("Website công khai chỉ hỗ trợ HTTP, HTTPS hoặc TLS.")
        if self.service_type in ("tcp", "tls") and self.port is None:
            raise ValueError("port is required for TCP/TLS")
        if (not self.path.startswith("/") or "#" in self.path or "?" in self.path or "\\" in self.path
                or any(ord(c) < 33 or ord(c) > 126 for c in self.path)):
            raise ValueError("path must be an absolute path without query or fragment")
        return self


class DevicePatch(DeviceInput):
    pass
