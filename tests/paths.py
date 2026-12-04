"""Locations of test inputs.

The shared conformance vectors come from the published ``ebb-conformance``
release asset. Extract it into ``conformance/`` (see ``tools/fetch-conformance.sh``)
or point ``EBB_CONFORMANCE_DIR`` at an extracted copy.
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
VECTORS = Path(os.environ.get("EBB_CONFORMANCE_DIR", ROOT / "conformance")) / "vectors"
