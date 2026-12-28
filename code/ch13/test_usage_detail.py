"""用临时账本测试第 13 章的两个查询接口，无需调用模型。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import main


class UsageDetailTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.log = main.UsageLog(Path(tmp) / "usage.jsonl")
        self.enterContext(patch.object(main, "usage_log", self.log))
        self.client = self.enterContext(TestClient(main.app))

    def items(self, **params):
        response = self.client.get("/api/usage/log", params=params)
        self.assertEqual(response.status_code, 200)
        return response.json()["items"]

    def test_other_sessions_do_not_push_out_matching_calls(self):
        first = {"session_id": "a", "kind": "model_call", "input_tokens": 7}
        self.log.append(first)
        for i in range(200):
            self.log.append({"session_id": "b", "kind": "tool", "ts": i})
        summary = self.client.get("/api/usage", params={"session_id": "a"}).json()["summary"]
        self.assertEqual(summary["model_calls"], 1)
        self.assertEqual(self.items(session_id="a"), [first])
        self.assertEqual(self.items(session_id="missing"), [])
        self.assertEqual([row["ts"] for row in self.items(limit=2)], [199, 198])

    def test_limit_counts_valid_matching_rows_newest_first(self):
        self.assertEqual(self.items(), [])
        for i in range(5):
            self.log.append({"session_id": "ab"[i % 2], "kind": "tool", "ts": i})
        with self.log.path.open("ab") as fp:
            # 最后一条记录恰好写到一个汉字中间。
            fp.write('\n{"partial":\n{"tool":"查询'.encode("utf-8")[:-1])
        rows = self.items(session_id="a", limit=2)
        self.assertEqual([row["ts"] for row in rows], [4, 2])
        self.assertEqual(self.log.summary("a")["tool_calls"], 3)

    def test_limit_bounds(self):
        for limit in (-1, 0, 201):
            with self.subTest(limit=limit):
                response = self.client.get("/api/usage/log", params={"limit": limit})
                self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
