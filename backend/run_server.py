import sys
import asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import uvicorn

def get_selector_loop():
    return asyncio.SelectorEventLoop()

if __name__ == "__main__":
    loop_param = get_selector_loop if sys.platform == "win32" else "asyncio"
    config = uvicorn.Config("app.main:app", host="127.0.0.1", port=8000, loop=loop_param)
    server = uvicorn.Server(config)
    server.run()
