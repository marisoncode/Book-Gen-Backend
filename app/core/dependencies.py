import logging
from functools import lru_cache
from app.core.config import settings
from app.services.storage.base import ProjectStorage
from app.services.storage.json_storage import LocalJsonProjectStorage

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_storage() -> ProjectStorage:
    mongo_uri = (settings.MONGODB_URI or "").strip()
    if mongo_uri:
        from app.services.storage.mongo_storage import MongoProjectStorage

        db_name = (settings.MONGODB_DB_NAME or "miway_book_studio").strip()
        logger.info("Connecting persistent storage to MongoDB Atlas (db=%s)", db_name)
        return MongoProjectStorage(settings.storage_path, mongo_uri, db_name)
    return LocalJsonProjectStorage(settings.storage_path)
