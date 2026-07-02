"""Relative import form: from .core import helper."""
from .core import helper


def use():
    return helper(2)
