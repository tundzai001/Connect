"""ASGI entrypoint for Aitogy Connect deployments."""

from .control_plane import create_app


app = create_app()
