"""Zero static in-edges, but functions are decorator-registered -> UNKNOWN_DYNAMIC."""
from pkg.core import helper

# from pkg.dead import x   <- commented import: must NOT create an edge


class _Router:
    def get(self, path):
        def deco(fn):
            return fn
        return deco


router = _Router()


@router.get("/thing")
def read_thing():
    return helper(1)
