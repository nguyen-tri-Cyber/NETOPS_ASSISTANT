import unittest

from services.agent.tool_handler import (
    ERR_INVALID_ARGS, ERR_NOT_ALLOWED, ERR_OUT_OF_SCOPE,
    build_tool_message, check_result, normalize_call, parse_llm_tool_calls,
    rejected_result, validate_call, validate_plan,
)
from shared.fixtures import HOST, call_tool
from shared.contracts import ToolResult


def c(name, **args):
    return {"name": name, "arguments": args}


class ValidateCallTests(unittest.TestCase):
    def test_valid_calls_from_contract(self):
        for call in (c("ping_host", host=HOST), c("dns_lookup", host=HOST),
                     c("check_port", host=HOST, port=443), c("read_log", log_id="sample")):
            self.assertEqual(validate_call(call), (True, "OK"), call)

    def test_unknown_tool(self):
        for name in ("ping", "rm_rf", None, ""):
            self.assertEqual(validate_call(c(name, host=HOST)), (False, ERR_NOT_ALLOWED))

    def test_injection_and_wrong_target(self):
        self.assertEqual(validate_call(c("ping_host", host="8.8.8.8; rm -rf /")), (False, ERR_INVALID_ARGS))
        self.assertEqual(validate_call(c("ping_host", host="$(whoami)")), (False, ERR_INVALID_ARGS))
        # Hợp lệ về kiểu nhưng ngoài phạm vi lab (enum) -> OUT_OF_SCOPE
        self.assertEqual(validate_call(c("ping_host", host="google.com")), (False, ERR_OUT_OF_SCOPE))
        self.assertEqual(validate_call(c("check_port", host=HOST, port=22)), (False, ERR_OUT_OF_SCOPE))

    def test_bad_arguments(self):
        self.assertFalse(validate_call(c("ping_host"))[0])                        # thiếu host
        self.assertFalse(validate_call(c("ping_host", host=HOST, flags="-f"))[0])  # tham số lạ
        self.assertFalse(validate_call(c("check_port", host=HOST, port="443"))[0])  # sai kiểu
        self.assertFalse(validate_call(c("check_port", host=HOST, port=True))[0])   # bool
        self.assertFalse(validate_call({"name": "ping_host", "arguments": "x"})[0])
        self.assertFalse(validate_call({"name": "ping_host", "arguments": None})[0])

    def test_extended_enum_still_blocks_injection(self):
        # Mô phỏng giai đoạn thật: schema không còn enum nhưng vẫn phải chặn ký tự lạ.
        tools = [{"name": "ping_host", "inputSchema": {
            "type": "object", "properties": {"host": {"type": "string"}},
            "required": ["host"], "additionalProperties": False}}]
        self.assertTrue(validate_call(c("ping_host", host="example.com"), tools)[0])
        self.assertEqual(validate_call(c("ping_host", host="a.com && ls"), tools), (False, ERR_INVALID_ARGS))
        self.assertTrue(validate_call(c("ping_host", host="192.0.2.10"), tools)[0])


class PlanAndHelpersTests(unittest.TestCase):
    def test_plan_limit_three(self):
        calls = [c("ping_host", host=HOST)] * 4
        self.assertEqual([ok for ok, _ in validate_plan(calls)], [True, True, True, False])

    def test_normalize(self):
        out = normalize_call(c("ping_host", host=f"  {HOST.upper()} "))
        self.assertEqual(out["arguments"]["host"], HOST)

    def test_rejected_result_is_valid_toolresult(self):
        r = rejected_result("ping", ERR_NOT_ALLOWED)
        self.assertFalse(r.ok)
        self.assertTrue(r.simulated)
        self.assertEqual(r.error, ERR_NOT_ALLOWED)

    def test_check_result(self):
        ok = call_tool("ping_host", {"host": HOST})
        self.assertTrue(check_result(c("ping_host", host=HOST), ok))
        self.assertFalse(check_result(c("dns_lookup", host=HOST), ok))

    def test_parse_openai_style(self):
        raw = {"tool_calls": [
            {"id": "x", "function": {"name": "ping_host", "arguments": f'{{"host": "{HOST}"}}'}},
            {"id": "y", "function": {"name": "ping_host", "arguments": "{bad"}},
        ]}
        calls = parse_llm_tool_calls(raw)
        self.assertEqual(validate_call(calls[0]), (True, "OK"))
        self.assertEqual(validate_call(calls[1]), (False, ERR_INVALID_ARGS))
        self.assertEqual(parse_llm_tool_calls({"content": "hi"}), [])

    def test_build_tool_message(self):
        m = build_tool_message("call-1", ToolResult(name="ping_host", ok=True, simulated=True, data={"x": 1}))
        self.assertEqual((m["role"], m["tool_call_id"], m["name"]), ("tool", "call-1", "ping_host"))
        self.assertIn('"ok": true', m["content"])


if __name__ == "__main__":
    unittest.main()
