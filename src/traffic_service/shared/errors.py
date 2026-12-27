"""Technical errors shared by all modules."""


class StorageError(Exception):
    """Storage failed or returned corrupt data, whatever the technology."""


class StorageBusy(StorageError):
    """Storage could not start the write in time. Nothing was saved."""
