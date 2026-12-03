"""The JSON error response every API view returns (2026-12-03 code cleanup, owner decision: one shared copy
instead of the same helper in each view module). Body and status are unchanged: {"error": code, "message": message,
**extra} with the given HTTP status."""
from rest_framework.response import Response


def error_response(status, code, message, **extra):
    return Response({"error": code, "message": message, **extra}, status=status)
