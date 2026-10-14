"""Aitogy Connect control plane.

Imports stay lazy so lightweight helpers (for example the in-memory agent
registry) remain testable without installing the production database stack.
"""


def create_app(*args, **kwargs):
    from .main import create_app as factory

    return factory(*args, **kwargs)


def run() -> None:
    from .__main__ import run as start

    start()


__all__ = ["create_app", "run"]
