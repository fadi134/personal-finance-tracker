from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.utils.logger import logger


def register_exception_handlers(app: FastAPI):
    # Catch errors before Starlette's outer ServerErrorMiddleware can re-raise
    # them to the server logger (which could print financial SQL parameters).
    @app.middleware('http')
    async def unexpected_error_boundary(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:
            route = getattr(request.scope.get('route'), 'path', '<unmatched>')
            logger.error('Unhandled error on %s %s (%s)', request.method, route,
                         type(exc).__name__)
            return JSONResponse(status_code=500,
                                content={'detail': 'An unexpected error occurred.'})

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Pydantic's default errors include raw input values, which may contain
        # passwords or even a whole malformed registration request.
        if request.url.path.startswith('/auth/'):
            detail = [{key: item[key] for key in ('loc', 'msg', 'type') if key in item}
                      for item in exc.errors()]
            return JSONResponse(status_code=422, content={'detail': detail})
        return await request_validation_exception_handler(request, exc)
