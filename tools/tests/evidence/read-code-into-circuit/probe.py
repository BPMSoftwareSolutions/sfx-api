#!/usr/bin/env python3
# leading
import json
import os.path
from .x import helper
from .. import sibling
from ..pkg.mod import thing

def read_things(a="x", b=2, c=True, d=[], e={}, g=f"t", h=None, i=-1.5, j=(1, 2), k=b"r", *, l, m=0.25):
    """Reads things."""
    if not l:
        raise ValueError("no l")
    os.path.join(a, sibling(b), thing(c))
    return self.wrap(helper(json.dumps(a), b, c, d, e, g, h, i, j, k, m))
