"""API errors and the handlers that turn them into JSON responses.

Every error response has the same shape:
    {"error": "<message>", "code": "<machine_readable_code>", "details": {...}}   # details is optional
"""
from flask import jsonify
from werkzeug.exceptions import HTTPException


class APIError(Exception):
    """Base class: raise a subclass from a route or service to send that status code."""
    status = 500
    code = "internal_error"

    def __init__(self, message, *, code=None, details=None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        self.details = details

    def to_response(self):
        body = {"error": self.message, "code": self.code}
        if self.details:
            body["details"] = self.details
        return jsonify(body), self.status


class ValidationError(APIError):
    """400: the request's input is invalid. `details` maps field name -> problem."""
    status = 400
    code = "validation_error"

    def __init__(self, details, message="Some fields are invalid."):
        super().__init__(message, details=details)


class Unauthorized(APIError):
    """401: not logged in, or wrong credentials."""
    status = 401
    code = "unauthorized"


class Forbidden(APIError):
    """403: logged in but not allowed to do this."""
    status = 403
    code = "forbidden"


class NotFound(APIError):
    """404: the thing doesn't exist, or the user isn't allowed to see it."""
    status = 404
    code = "not_found"


class Conflict(APIError):
    """409: the request clashes with existing data (duplicate name, not enough in the pantry, ...)."""
    status = 409
    code = "conflict"


def register_error_handlers(app):
    @app.errorhandler(APIError)
    def handle_api_error(error):
        return error.to_response()

    # Flask's own errors (unknown URL, wrong method, bad JSON...) as JSON instead of HTML pages.
    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        code = (error.name or "error").lower().replace(" ", "_")
        return jsonify({"error": error.description, "code": code}), error.code

    @app.errorhandler(Exception)
    def handle_unexpected(error):
        app.logger.exception("Unhandled error")
        return jsonify({"error": "Something went wrong on the server.", "code": "internal_error"}), 500
