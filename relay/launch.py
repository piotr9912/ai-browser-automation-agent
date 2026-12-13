"""Start one local Relay instance on its own OS-assigned port."""

import asyncio
import socket
import webbrowser

import uvicorn

from .app import app


class DesktopServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            url = f"http://127.0.0.1:{app.state.port}/"
            print(f"Relay 1.0 | {url}", flush=True)
            try:
                await asyncio.to_thread(webbrowser.open_new_tab, url)
            except (OSError, webbrowser.Error):
                print("Otworz powyzszy adres w przegladarce.", flush=True)


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        app.state.port = sock.getsockname()[1]
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=app.state.port,
            access_log=False,
            proxy_headers=False,
        )
        DesktopServer(config).run(sockets=[sock])


if __name__ == "__main__":
    main()
