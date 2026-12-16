"""Start Backlink Hunter: python -m app [--reload]"""
import sys
import webbrowser
import threading

import uvicorn

from app.config import settings


def main() -> None:
    reload = "--reload" in sys.argv
    url = f"http://{'localhost' if settings.host in ('127.0.0.1', '0.0.0.0') else settings.host}:{settings.port}"
    if "--no-browser" not in sys.argv and not reload:
        threading.Timer(2.5, lambda: webbrowser.open(url)).start()
    print(f"\n  Backlink Hunter is running at {url}\n  Press Ctrl+C to stop.\n")
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=reload, log_level="warning")


if __name__ == "__main__":
    main()
