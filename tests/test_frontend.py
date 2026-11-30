import unittest
from fastapi.testclient import TestClient
from services.frontend.main import app
import json

class FrontendServiceTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_endpoint(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["service"], "frontend")
        self.assertIn("mode", data)
        self.assertEqual(data["contract_version"], "0.1")

    def test_index_html_served(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/html", res.headers["content-type"])
        self.assertIn("NetOps Assistant", res.text)
        self.assertIn("Nhóm 1 - Frontend", res.text)
        self.assertIn('id="question"', res.text)
        self.assertIn('id="tools"', res.text)
        self.assertIn('id="answer"', res.text)
        self.assertIn('id="send"', res.text)
        self.assertIn('id="cancel"', res.text)
        self.assertIn('id="state"', res.text)

    def test_chat_mock_streaming_valid(self):
        payload = {"question": "Tại sao máy chủ LMS không truy cập được?"}
        res = self.client.post("/api/v1/chat", json=payload)
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/event-stream", res.headers["content-type"])
        
        events = []
        event_name = None
        data_lines = []
        for line in res.text.split("\n"):
            line = line.strip()
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
            elif not line and event_name and data_lines:
                events.append((event_name, json.loads("".join(data_lines))))
                event_name = None
                data_lines = []

        event_types = [e[0] for e in events]
        self.assertIn("meta", event_types)
        self.assertIn("tool_start", event_types)
        self.assertIn("tool_result", event_types)
        self.assertIn("delta", event_types)
        self.assertIn("usage", event_types)
        self.assertEqual(events[-1][0], "done")
        self.assertEqual(events[-1][1]["status"], "ok")

    def test_chat_invalid_schema_rejected(self):
        # Empty question
        res = self.client.post("/api/v1/chat", json={"question": ""})
        self.assertEqual(res.status_code, 422)

        # Missing question
        res = self.client.post("/api/v1/chat", json={})
        self.assertEqual(res.status_code, 422)

        # Question too long (>2000 chars)
        res = self.client.post("/api/v1/chat", json={"question": "A" * 2001})
        self.assertEqual(res.status_code, 422)

if __name__ == "__main__":
    unittest.main()
