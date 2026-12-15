"""Start the local desk and open a browser after the first successful response."""

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

if getattr(sys, "frozen", False):
    os.environ.setdefault(
        "DANXU_DB", str(Path(sys.executable).parent / "data" / "orders.sqlite3")
    )


def ready(url):
    try:
        with build_opener(ProxyHandler({})).open(
            url + "/api/state", timeout=1
        ) as response:
            return response.read(11).startswith(b'{"orders":')
    except OSError:
        return False


def open_when_ready(url):
    for _ in range(100):
        if ready(url):
            webbrowser.open(url)
            break
        time.sleep(0.15)


def main():
    port = int(os.getenv("DANXU_PORT", "8787"))
    url = f"http://127.0.0.1:{port}"
    launch = "--no-browser" not in sys.argv
    if ready(url):
        if launch:
            webbrowser.open(url)
        return
    import uvicorn

    from app import app

    print("Danxu |", url, "| Keep this window open. Press Ctrl+C to stop.")
    if launch:
        threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=port,
        access_log=False,
        loop="asyncio",
        http="h11",
        ws="none",
        proxy_headers=False,
    )


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit):
        import traceback

        traceback.print_exc()
        if "--no-browser" not in sys.argv:
            input("Check the error above. Press Enter to exit.")
        raise
