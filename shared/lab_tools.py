"""Shared input schemas for the three read-only lab checks (fixture is separate)."""
import ipaddress
import re
import math

from jsonschema import Draft202012Validator, ValidationError

HOST = {"type": "string", "minLength": 1, "maxLength": 253}


def tool(name, properties, required):
    return {"name": name, "description": f"Read-only lab diagnostic: {name}",
            "inputSchema": {"type": "object", "properties": properties,
                            "required": required, "additionalProperties": False}}


LAB_TOOLS = [
    tool("ping_host", {"host": HOST, "count": {"type": "integer", "minimum": 1, "maximum": 4}}, ["host"]),
    tool("dns_lookup", {"host": HOST}, ["host"]),
    tool("check_port", {"host": HOST, "port": {"type": "integer", "minimum": 1, "maximum": 65535},
                        "timeout_sec": {"type": ["number", "null"], "minimum": 0.5, "maximum": 5}},
         ["host", "port"]),
    tool("read_log", {"log_id": {"type": "string", "minLength": 1, "maxLength": 64, "pattern": "^[a-zA-Z0-9_-]+$"},
                      "max_lines": {"type": "integer", "minimum": 1, "maximum": 50}}, ["log_id"]),
]


def validate_lab_call(name, arguments):
    schema = next((t["inputSchema"] for t in LAB_TOOLS if t["name"] == name), None)
    if schema is None:
        raise ValueError("Công cụ không được phép.")
    try:
        Draft202012Validator(schema).validate(arguments)
    except ValidationError:
        raise ValueError("Tham số công cụ không hợp lệ.") from None
    for key in ("count", "port", "max_lines"):
        if key in arguments and type(arguments[key]) is not int:
            raise ValueError("Tham số phải là số nguyên, không ép kiểu.")
    timeout = arguments.get("timeout_sec")
    if timeout is not None and (isinstance(timeout, bool) or not math.isfinite(timeout)):
        raise ValueError("Timeout phải là số hữu hạn.")
    if "log_id" in arguments:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", arguments["log_id"]):
            raise ValueError("log_id không hợp lệ.")
    if "host" in arguments:
        host = arguments["host"]
        try:
            ipaddress.ip_address(host)
        except ValueError:
            if not re.fullmatch(r"(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)*[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.?", host):
                raise ValueError("Host không hợp lệ.") from None
