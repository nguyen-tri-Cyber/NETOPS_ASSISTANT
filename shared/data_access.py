"""Read-only data contracts shared by the application and model gateway."""
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from shared.target_classification import TargetCategory, TargetKind


DATA_FIELDS = {
    'devices':'id name host service_type target_scope target_category target_kind port path interval_seconds timeout_seconds enabled authorized status next_check_at created_at',
    'checks':'id device_id checked_at ok latency_ms http_status cert_expires_at error_code detail identity_revision',
    'metrics':'id device_id measured_at name value unit',
    'incidents':'id device_id source opened_at recovered_at superseded_at identity_revision acknowledged_at acknowledged_by severity failure_count recovery_count summary',
    'diagnostics':'id device_id measured_at actor protocol source result',
    'notifications':'id incident_id event channel status attempts last_error created_at sent_at next_attempt_at',
    'audit':'id occurred_at actor action object_type object_id detail',
    'users':'id username role enabled',
    'settings':'id name enabled configured_destinations notice',
    'knowledge':'id name description',
}
TIME_FIELDS = {'devices':'created_at', 'checks':'checked_at', 'metrics':'measured_at',
               'incidents':'opened_at', 'diagnostics':'measured_at', 'notifications':'created_at', 'audit':'occurred_at'}


class DataQuery(BaseModel):
    model_config = ConfigDict(extra='forbid')
    resource: Literal['devices', 'checks', 'metrics', 'incidents', 'diagnostics',
                      'notifications', 'audit', 'users', 'settings', 'knowledge']
    device_id: int | None = Field(default=None, ge=1)
    incident_id: int | None = Field(default=None, ge=1)
    search: str | None = Field(default=None, min_length=1, max_length=253)
    service_type: Literal['icmp', 'dns', 'tcp', 'http', 'https', 'tls'] | None = None
    target_category: TargetCategory | None = None
    target_kind: TargetKind | None = None
    status: str | None = Field(default=None, min_length=1, max_length=48)
    enabled: bool | None = None
    authorized: bool | None = None
    ok: bool | None = None
    error_code: str | None = Field(default=None, min_length=1, max_length=48)
    metric_name: str | None = Field(default=None, min_length=1, max_length=48)
    protocol: str | None = Field(default=None, min_length=1, max_length=16)
    severity: str | None = Field(default=None, min_length=1, max_length=16)
    channel: str | None = Field(default=None, min_length=1, max_length=24)
    actor: str | None = Field(default=None, min_length=1, max_length=80)
    action: str | None = Field(default=None, min_length=1, max_length=80)
    role: Literal['viewer', 'operator', 'admin'] | None = None
    fields: list[str] | None = Field(default=None, min_length=1, max_length=16)
    since: datetime | None = None
    until: datetime | None = None
    before_id: int | None = Field(default=None, ge=1)
    limit: int = Field(default=50, ge=1, le=50)
    aggregate: Literal['count', 'values', 'stats'] = 'values'
    group_by: Literal['service_type', 'target_category', 'target_kind', 'status', 'device_id', 'name', 'error_code',
                      'protocol', 'severity', 'channel', 'action', 'role'] | None = None

    @field_validator('since', 'until')
    @classmethod
    def aware_time(cls, value):
        if value is not None and value.utcoffset() is None:
            raise ValueError('Time must include timezone offset')
        return value.astimezone(timezone.utc) if value else value

    @model_validator(mode='after')
    def ordered_range(self):
        if self.since and self.until and self.since > self.until:
            raise ValueError('since must precede until')
        return self


class DataPlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    queries: list[DataQuery] = Field(default_factory=list, max_length=3)


class DataPlanRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    question: str = Field(min_length=1, max_length=1200)
    messages: list[dict[str, str]] = Field(default_factory=list, max_length=8)
    device_id: int | None = Field(default=None, ge=1)
    target_category: TargetCategory | None = None
    observed_at: datetime
    resources: list[str] = Field(max_length=10)
