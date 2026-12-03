"""Validate read-only tool plans before binding and executing device targets."""
from shared.tool_catalog import TOOLS, validate_tool_call

class ToolValidationError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(message)

def validate_tool_plan(calls):
    if len(calls) > 3:
        raise ToolValidationError('TOO_MANY_TOOL_CALLS', 'Tối đa 3 công cụ mỗi lượt.')
    allowed = {tool['name'] for tool in TOOLS}
    for call in calls:
        if call.name not in allowed:
            raise ToolValidationError('TOOL_NOT_ALLOWED', 'Công cụ không được phép.')
        try:
            validate_tool_call(call.name, call.arguments)
        except ValueError as error:
            raise ToolValidationError('INVALID_ARGUMENTS', str(error)) from error
    return calls
