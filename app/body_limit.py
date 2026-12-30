"""
Caps the size of a request body before anything reads it into memory.

The CSRF middleware buffers and parses every form POST, the login form
included, and FastAPI reads a JSON body before it checks permissions. So
the cap has to sit in front of both, and a visitor who isn't logged in
gets a much smaller one: only a logged-in browser uploads files.
"""
from fastapi import HTTPException
from fastapi.responses import PlainTextResponse
from starlette.requests import Request

from app.auth import verify_session_token
from app.backup import MAX_RESTORE_UPLOAD_BYTES

# API clients and webhooks count as "not logged in": they send JSON only.
ANONYMOUS_MAX_BYTES = 2 * 1024 * 1024
# The largest upload there is, plus room for the form around it.
SESSION_MAX_BYTES = MAX_RESTORE_UPLOAD_BYTES + 1024 * 1024


class BodyLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        request = Request(scope)
        # Signature and age only, no database: enough to tell a browser that
        # logged in from anybody on the internet. The routes still check the user.
        session = verify_session_token(request.cookies.get("session") or "")
        limit = SESSION_MAX_BYTES if session else ANONYMOUS_MAX_BYTES
        too_large = PlainTextResponse("Content Too Large", status_code=413)

        length = request.headers.get("content-length", "")
        if length.isdecimal() and int(length) > limit:
            return await too_large(scope, receive, send)

        # A chunked body announces no length, so count what arrives as well.
        received = 0
        started = refused = False

        async def limited_receive():
            nonlocal received, refused
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    refused = True
                    raise HTTPException(status_code=413)
            return message

        async def guarded_send(message):
            nonlocal started
            # FastAPI turns an error while reading a body into its own 400;
            # the 413 below replaces whatever the app answers.
            if refused and not started:
                return
            started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not refused or started:
                raise
        if refused and not started:
            await too_large(scope, receive, send)
