"""第 9 章：开工前先跑一遍，看清会话是怎么活下来的。

前三段只碰 AgentState，不调模型；第 4 段用假模型造一个 Agent。全程不需要 API key。
四段输出：两个 state 各记各的、磁盘上多出两个文件、删掉对象还能读回、读回的 state 里留着上一轮进度时新开一轮会怎样。

    cd code/ch09 && python probe_state.py
"""

import asyncio
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from agentscope.agent import Agent                            # noqa: E402
from agentscope.formatter import OpenAIChatFormatter          # noqa: E402
from agentscope.message import TextBlock, UserMsg             # noqa: E402
from agentscope.model import (                                # noqa: E402
    ChatModelBase,
    ChatResponse,
    ChatUsage,
    FinishedReason,
)
from agentscope.state import AgentState                       # noqa: E402
from agentscope.tool import TaskCreate                        # noqa: E402

from store import JsonStateStore                              # noqa: E402

USER, AGENT = "mu", "buddy"


class ScriptedModel(ChatModelBase):
    """假模型：不联网，只回一句话，顺便记下每次被调用时看到的工具和 cur_iter。"""

    def __init__(self) -> None:
        self.model = "scripted"
        self.stream = False
        self.context_size = 32_000
        self.parameters = None
        self.max_retries = 0
        self.retry_delay = 0.0
        self.credential = None
        self.formatter = OpenAIChatFormatter()
        self.agent = None
        self.seen: list[tuple[list[str], int]] = []

    async def __call__(self, messages, tools=None, tool_choice=None, **kwargs):
        names = [t.get("function", {}).get("name") for t in (tools or [])]
        self.seen.append((names, self.agent.state.cur_iter))
        return ChatResponse(
            content=[TextBlock(type="text", text="收到。")],
            is_last=True, id="r1", type="chat_response",
            usage=ChatUsage(input_tokens=120, output_tokens=2, time=0.01),
            finished_reason=FinishedReason.COMPLETED,
        )


async def main() -> None:
    root = HERE / "sandbox" / "_probe_sessions"
    shutil.rmtree(root, ignore_errors=True)
    store = JsonStateStore(str(root))

    # ---------- 1. 记忆跟着 state 走，不跟着程序走 ----------
    print("--- 1. 同一个进程里两个 state，各记各的")
    a, b = AgentState(), AgentState()
    a.context.append(UserMsg(name="user", content="我的周报固定分三段：进度、问题、下周计划"))
    print(f"  state a：{len(a.context)} 条消息　id {a.session_id[:8]}…")
    print(f"  state b：{len(b.context)} 条消息　id {b.session_id[:8]}…")
    print(f"  往 a 塞了一句话，b 里照样是 {len(b.context)} 条")

    # ---------- 2. 三个键，三层目录 ----------
    print()
    print("--- 2. 存下来之后，磁盘上是这个形状")
    await TaskCreate().call(_agent_state=a, subject="写进度", description="本周完成项")
    await TaskCreate().call(_agent_state=a, subject="写问题", description="阻塞项")
    store.save(USER, AGENT, a)
    for p in sorted(root.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(root).as_posix()}　{p.stat().st_size} B")

    # ---------- 3. 删掉内存对象，再从文件读回来 ----------
    print()
    print("--- 3. 把内存里的 state 删掉，再从文件读回来")
    sid = a.session_id
    del a
    print("  del 掉了，进程里已经没有这个对象")
    back = store.load(USER, AGENT, sid)
    print(f"  读回一条：{back.context[0].get_text_content()}")
    print(f"  任务：{[t.subject for t in back.tasks_context.tasks]}")
    print(f"  消息 {len(back.context)} 条　session_id 是不是同一个：{back.session_id == sid}")

    # ---------- 4. 读回的 state 里留着上一轮的进度，新开一轮会怎样 ----------
    print()
    print("--- 4. 读回的 state 里留着上一轮的进度，新开一轮会怎样")
    back.reply_context.structured_schema = {"type": "object", "properties": {}}
    back.reply_context.cur_iter = 3
    back.tool_context.activated_groups = ["reporting"]
    store.save(USER, AGENT, back)
    print("  存盘时：structured_schema 有值　cur_iter=3　activated_groups=['reporting']")
    again = store.load(USER, AGENT, sid)
    print(
        f"  读回后：structured_schema 有值={again.reply_context.structured_schema is not None}　"
        f"cur_iter={again.reply_context.cur_iter}　"
        f"activated_groups={again.tool_context.activated_groups}",
    )
    model = ScriptedModel()
    agent = Agent(name="Buddy", system_prompt="你叫 Buddy。", model=model, state=again)
    model.agent = agent
    await agent.reply(UserMsg(name="user", content="今天几号"))
    tools, cur_iter = model.seen[0]
    print(
        f"  接着问一句，模型第一次被调用时：cur_iter={cur_iter}　"
        f"带结构化工具={'是' if 'GenerateStructuredOutput' in tools else '否'}",
    )
    print("  load() 没动这些字段，是框架在新一轮开头自己重建了 reply_context")

    shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
