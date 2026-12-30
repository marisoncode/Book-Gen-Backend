from functools import lru_cache
from app.core.config import settings
from app.services.storage.base import ProjectStorage
from app.services.storage.json_storage import LocalJsonProjectStorage


@lru_cache(maxsize=1)
def get_storage() -> ProjectStorage:
    return LocalJsonProjectStorage(settings.storage_path)
