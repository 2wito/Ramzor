"""Technical errors shared by all modules."""


class StorageError(Exception):
    """Storage failed or returned corrupt data, whatever the technology."""
