"""第 12 章 SSE 订阅测试。执行 python code/ch12/test_stream.py，无需模型或 API Key。"""

import asyncio
import unittest
from unittest.mock import patch

import server


class StreamTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        registry = server.InteractiveRegistry()
        self.session = registry.create(lambda: None)
        self.enterContext(patch.object(server, "registry", registry))
        self.enterContext(patch.object(server, "HEARTBEAT", 0.01))
        response = await server.stream(self.session.session_id)
        self.stream = response.body_iterator

        async def close_stream() -> None:
            await self.stream.aclose()

        self.addAsyncCleanup(close_stream)
        self.assertEqual(await anext(self.stream), ": connected\n\n")

    async def test_heartbeats_keep_the_subscription_alive(self):
        async with asyncio.timeout(2):
            for _ in range(2):
                self.assertEqual(await anext(self.stream, None), ": ping\n\n")

            self.session._emit("done", {"session_id": self.session.session_id})
            self.assertEqual(await anext(self.stream), self.session.buffer[-1])
            self.session.subscribers[0].put_nowait(None)
            self.assertIsNone(await anext(self.stream, None))
            self.assertEqual(self.session.subscribers, [])

    async def test_disconnect_during_heartbeat(self):
        async with asyncio.timeout(2):
            self.assertEqual(await anext(self.stream, None), ": ping\n\n")
            self.assertEqual(len(self.session.subscribers), 1)
            await self.stream.aclose()
            self.assertEqual(self.session.subscribers, [])

    async def test_disconnect_after_replay(self):
        async with asyncio.timeout(2):
            self.session._emit("USER_MESSAGE", {"text": "继续"})
            self.assertEqual(await anext(self.stream), self.session.buffer[-1])
            await self.stream.aclose()
            self.assertEqual(self.session.subscribers, [])


if __name__ == "__main__":
    unittest.main()
