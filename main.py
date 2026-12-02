"""Chat with the catalog agent in the terminal.

    python main.py            # interactive
    python main.py --verbose  # also log model timings and tool calls
"""

import asyncio
import logging
import sys
import uuid
import warnings

warnings.filterwarnings("ignore")

from dotenv import load_dotenv

load_dotenv()

from agent.agent import build_agent
from services.llm import MissingAPIKeyError


async def chat() -> None:
    if "--verbose" in sys.argv:
        logging.basicConfig(level=logging.INFO, format="  [%(name)s] %(message)s")
    try:
        agent = build_agent()
    except MissingAPIKeyError as e:
        sys.exit(f"error: {e}")
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    print("Catalog agent. Type 'quit' to exit.\n")
    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in {"quit", "exit"}:
            break
        if not text:
            continue
        result = await agent.ainvoke({"messages": [{"role": "user", "content": text}]}, config)
        print(f"agent> {result['messages'][-1].content}\n")


if __name__ == "__main__":
    asyncio.run(chat())
