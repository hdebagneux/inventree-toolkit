"""A small, well-tested toolkit around the InvenTree REST API."""

from .client import InvenTreeClient, Part, InvenTreeError
from .bulk import import_csv, ImportReport

__version__ = "0.1.0"
__all__ = ["InvenTreeClient", "Part", "InvenTreeError", "import_csv", "ImportReport"]
