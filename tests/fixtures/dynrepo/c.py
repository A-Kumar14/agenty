"""Non-literal dynamic import: taints the WHOLE repo as unresolved-dynamic."""
import importlib
import os


def load():
    return importlib.import_module(os.environ["PLUGIN"])
