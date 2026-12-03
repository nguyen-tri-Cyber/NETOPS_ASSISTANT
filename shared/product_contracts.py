"""Private Agent contracts; only the application gateway can supply device targets."""
from pydantic import BaseModel, ConfigDict, Field
from shared.contracts import ConversationMessage
from shared.target_classification import TargetCategory


class ProductTarget(BaseModel):
    model_config = ConfigDict(extra='forbid')
    device_id: int = Field(ge=1)
    alias: str = Field(pattern=r'^device-[0-9]+$')
    host: str = Field(min_length=1, max_length=253)
    port: int | None = Field(default=None, ge=1, le=65535)
    service_type: str
    log_source: str | None = None


class ProductAgentRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    question: str = Field(min_length=1, max_length=1600)
    targets: list[ProductTarget] = Field(max_length=5)
    evidence: dict
    messages: list[ConversationMessage] = Field(default_factory=list, max_length=8)


class ProductChatInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    question: str = Field(min_length=1, max_length=1200)
    target_category: TargetCategory | None = None
    device_id: int | None = Field(default=None, ge=1)
    incident_id: int | None = Field(default=None, ge=1)
    messages: list[ConversationMessage] = Field(default_factory=list, max_length=8)
