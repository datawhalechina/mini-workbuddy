"""第 13 章并发记账测试。运行 python code/ch13/test_usage.py，无需模型或 API Key。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main


class UsageTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(main.usage_log, "path", Path(tmp) / "usage.jsonl"))
        registry = main.UsageRegistry()
        self.a = registry.create(lambda: None)
        self.b = registry.create(lambda: None)

    def test_interleaved_model_calls(self):
        self.a._emit("MODEL_CALL_START", {"ts": 100, "model_name": "alpha"})
        self.b._emit("MODEL_CALL_START", {"ts": 102, "model_name": "beta"})
        self.a._emit("MODEL_CALL_END", {"ts": 105, "input_tokens": 10})
        self.b._emit("MODEL_CALL_END", {"ts": 110, "input_tokens": 20})

        a, b = main.usage_log.read()
        self.assertEqual((a["model"], a["elapsed_ms"]), ("alpha", 5000))
        self.assertEqual((b["model"], b["elapsed_ms"]), ("beta", 8000))
        self.assertEqual(main.usage_log.summary(self.a.session_id)["input_tokens"], 10)
        self.assertEqual(main.usage_log.summary()["input_tokens"], 30)

    def test_resumed_tools_with_the_same_call_id(self):
        # 确认后续跑可能直接从 TOOL_RESULT_START 开始。
        call = {"tool_call_id": "ask_1", "tool_call_name": "ask_user"}
        self.a._emit("TOOL_RESULT_START", {**call, "ts": 100})
        self.b._emit("TOOL_RESULT_START", {**call, "ts": 102})
        self.a._emit("TOOL_RESULT_END", {"tool_call_id": "ask_1", "ts": 105})
        self.b._emit("TOOL_RESULT_END", {"tool_call_id": "ask_1", "ts": 110})

        a, b = main.usage_log.read()
        self.assertEqual((a["tool"], a["elapsed_ms"]), ("ask_user", 5000))
        self.assertEqual((b["tool"], b["elapsed_ms"]), ("ask_user", 8000))


if __name__ == "__main__":
    unittest.main()
