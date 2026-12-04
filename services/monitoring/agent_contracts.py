"""Explicit approval capabilities; no arbitrary URLs, commands or passwords from AI."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.monitoring.schemas import DeviceInput
from services.monitoring.product_api import DiagnosticInput
from services.monitoring.operations import TelegramSettings


class EmptyParameters(BaseModel):
    model_config=ConfigDict(extra='forbid')


class NewUserParameters(BaseModel):
    model_config=ConfigDict(extra='forbid')
    username: str = Field(min_length=3,max_length=80,pattern=r'^[a-zA-Z0-9_.-]+$')
    role: Literal['viewer','operator','admin']


# action -> existing endpoint name, validation model, target argument, review label
ACTIONS={
    'device.create':('create_device',DeviceInput,None,'Thêm mục tiêu'),
    'device.update':('update_device',DeviceInput,'device_id','Sửa cấu hình mục tiêu'),
    'device.delete':('delete_device',EmptyParameters,'device_id','Xóa mục tiêu và toàn bộ lịch sử liên quan'),
    'device.check':('check_device',EmptyParameters,'device_id','Chạy phép kiểm tra mạng mới'),
    'device.diagnostic':('diagnostic',DiagnosticInput,'device_id','Chạy chẩn đoán mạng mới'),
    'incident.acknowledge':('acknowledge',EmptyParameters,'incident_id','Tiếp nhận sự cố'),
    'notification.retry':('retry',EmptyParameters,'notification_id','Gửi lại thông báo thất bại'),
    'telegram.update':('update_settings',TelegramSettings,None,'Sửa người nhận và bật/tắt Telegram'),
    'user.create':('create_user',NewUserParameters,None,'Tạo tài khoản và cấp vai trò'),
}


class ActionRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    action: Literal['device.create','device.update','device.delete','device.check','device.diagnostic',
                    'incident.acknowledge','notification.retry','telegram.update','user.create']
    target_id: int | None = Field(default=None,ge=1)
    parameters: dict = Field(default_factory=dict)
    reason: str = Field(min_length=1,max_length=1000)

    @model_validator(mode='after')
    def validate_capability(self):
        _,model,target,_=ACTIONS[self.action]
        if bool(target)!=(self.target_id is not None):
            raise ValueError('target_id is required only for actions on an existing object')
        self.parameters=model.model_validate(self.parameters).model_dump(mode='json')
        return self


class ApprovalInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    password: str = Field(min_length=1,max_length=256)
    digest: str = Field(pattern=r'^[0-9a-f]{64}$')
    new_user_password: str | None = Field(default=None,min_length=12,max_length=256)
