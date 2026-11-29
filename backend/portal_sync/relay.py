"""Local relay in front of an India connection: retries when the proxy service turns a request away for a moment."""
import asyncio
import base64
import logging
from urllib.parse import unquote, urlparse

log = logging.getLogger("portal_sync.relay")
RETRY_STATUS = {403, 429, 500, 502, 503, 504}
ATTEMPTS = 6
HEAD_LIMIT = 65536


class Relay:
    def __init__(self, upstream: str):
        p = urlparse(upstream)
        self.host, self.port = p.hostname, p.port or 80
        cred = f"{unquote(p.username or '')}:{unquote(p.password or '')}"
        self.auth = b"Proxy-Authorization: Basic " + base64.b64encode(cred.encode()) + b"\r\n" if p.username else b""
        self.gate = asyncio.Semaphore(4)
        self.server = None
        self.local_port = 0

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.local_port = self.server.sockets[0].getsockname()[1]
        return self.local_port

    async def stop(self) -> None:
        if self.server:
            self.server.close()
            self.server = None

    async def _upstream(self, head: bytes):
        """Send one request head to the proxy service; returns (reader, writer, reply head) once it is accepted."""
        for attempt in range(ATTEMPTS):
            w = None
            try:
                async with self.gate:
                    r, w = await asyncio.wait_for(asyncio.open_connection(self.host, self.port), 15)
                    w.write(head)
                    await w.drain()
                    reply = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 40)
                status = int(reply.split(b" ", 2)[1])
                if status not in RETRY_STATUS or attempt == ATTEMPTS - 1:
                    return r, w, reply
            except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError, IndexError):
                pass
            if w:
                w.close()
            await asyncio.sleep(0.35 * (attempt + 1))
        return None, None, b""

    @staticmethod
    async def _pipe(reader, writer) -> None:
        try:
            while data := await reader.read(65536):
                writer.write(data)
                await writer.drain()
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            try:
                writer.close()
            except OSError:
                pass

    async def _client(self, reader, writer) -> None:
        up_w = None
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 30)
            if len(head) > HEAD_LIMIT:
                return
            lines = head[:-4].split(b"\r\n")
            is_connect = lines[0].upper().startswith(b"CONNECT ")
            keep = [ln for ln in lines[1:] if not ln.lower().startswith((b"proxy-authorization:", b"proxy-connection:"))]
            if not is_connect:
                keep = [ln for ln in keep if not ln.lower().startswith(b"connection:")] + [b"Connection: close"]
            out = lines[0] + b"\r\n" + self.auth + b"\r\n".join(keep) + (b"\r\n" if keep else b"") + b"\r\n"
            up_r, up_w, reply = await self._upstream(out)
            if not up_w:
                writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                await writer.drain()
                return
            writer.write(reply)
            await writer.drain()
            if is_connect and not reply.startswith((b"HTTP/1.1 200", b"HTTP/1.0 200")):
                return
            await asyncio.gather(self._pipe(reader, up_w), self._pipe(up_r, writer))
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        finally:
            for w in (writer, up_w):
                try:
                    if w:
                        w.close()
                except OSError:
                    pass
