"""Bound request bodies before multipart spooling and multipart header allocation."""

from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class UploadBodyLimitExceeded(MultiPartException):
    pass


class ArchiveMultipartParser(MultiPartParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, max_files=1, max_fields=0, **kwargs)
        self.header_bytes = 0
        self.finished = False

    def on_end(self) -> None:
        self.finished = True
        super().on_end()

    def _count_header(self, size: int) -> None:
        self.header_bytes += size
        if self.header_bytes > 16 * 1024:
            raise MultiPartException("Multipart headers exceed the allowed size.")

    def on_header_field(self, data: bytes, start: int, end: int) -> None:
        self._count_header(end - start)
        super().on_header_field(data, start, end)

    def on_header_value(self, data: bytes, start: int, end: int) -> None:
        self._count_header(end - start)
        super().on_header_value(data, start, end)

    async def parse(self):
        try:
            form = await super().parse()
            if not self.finished:
                await form.close()
                raise MultiPartException("Multipart body is incomplete.")
            return form
        except BaseException as exc:
            # Starlette closes on MultiPartException; also close on disconnects,
            # malformed parser data and cancellation before FormData is returned.
            for file in self._files_to_close_on_error:
                file.close()
            pending = [exc]
            while pending:
                error = pending.pop()
                if isinstance(error, UploadBodyLimitExceeded):
                    raise UploadBodyLimitExceeded(error.message) from None
                if isinstance(error, BaseExceptionGroup):
                    pending.extend(error.exceptions)
            raise


class UploadLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http" or scope["method"] != "POST"
            or scope["path"].rstrip("/") not in {
                "/api/v1/packages/import", "/api/v1/projects/import/archive"
            }
        ):
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        try:
            length = int(headers.get(b"content-length", b"0"))
            if length < 0:
                raise ValueError
        except ValueError:
            await JSONResponse({"detail": "Invalid Content-Length."}, status_code=400)(scope, receive, send)
            return
        if length > self.max_bytes:
            await JSONResponse({"detail": "Upload request exceeds the configured size limit."}, status_code=413)(scope, receive, send)
            return
        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise UploadBodyLimitExceeded("Upload request exceeds the configured size limit.")
            return message

        await self.app(scope, limited_receive, send)
