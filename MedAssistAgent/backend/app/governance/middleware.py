"""Pure-ASGI request body size limit. Unlike a Content-Length-only check this also stops chunked uploads."""
import json

_BODY = json.dumps({"error": {"code": "payload_too_large", "message": "Request body too large", "details": None, "request_id": None}}).encode()


class BodySizeLimitMiddleware:
    def __init__(self, app, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or self.max_bytes <= 0:
            return await self.app(scope, receive, send)

        rejected = False
        responded = False

        async def reject() -> None:
            nonlocal rejected, responded
            if rejected:
                return
            rejected = True
            if not responded:
                responded = True
                await send({"type": "http.response.start", "status": 413,
                            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(_BODY)).encode())]})
                await send({"type": "http.response.body", "body": _BODY})

        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared and declared.isdigit() and int(declared) > self.max_bytes:
            await reject()
            return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    await reject()
                if rejected:
                    return {"type": "http.disconnect"}  # tell the app the client is gone; it cannot read the rest
            return message

        async def guarded_send(message):
            nonlocal responded
            if rejected:
                return  # 413 already sent; drop whatever the aborted handler tries to emit
            if message["type"] == "http.response.start":
                responded = True
            await send(message)

        await self.app(scope, limited_receive, guarded_send)
