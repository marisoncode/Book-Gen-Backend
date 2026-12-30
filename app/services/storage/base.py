from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional
from app.schemas.book import (
    AssetMetadata,
    BookOutline,
    BookProject,
    PageData,
    ValidationReport,
)


class ProjectStorage(ABC):
    """Abstract storage interface so JSON storage can be replaced by a DB later."""

    @abstractmethod
    def create_book(self, book: BookProject) -> BookProject: ...

    @abstractmethod
    def get_book(self, book_id: str) -> Optional[BookProject]: ...

    @abstractmethod
    def list_books(self) -> List[BookProject]: ...

    @abstractmethod
    def update_book(self, book: BookProject) -> BookProject: ...

    @abstractmethod
    def delete_book(self, book_id: str) -> bool: ...

    @abstractmethod
    def save_outline(self, outline: BookOutline) -> BookOutline: ...

    @abstractmethod
    def get_outline(self, book_id: str) -> Optional[BookOutline]: ...

    @abstractmethod
    def save_page(self, page: PageData) -> PageData: ...

    @abstractmethod
    def get_page(self, book_id: str, page_id: str) -> Optional[PageData]: ...

    @abstractmethod
    def list_pages(self, book_id: str) -> List[PageData]: ...

    @abstractmethod
    def delete_page(self, book_id: str, page_id: str) -> bool: ...

    @abstractmethod
    def save_asset_metadata(self, asset: AssetMetadata) -> AssetMetadata: ...

    @abstractmethod
    def list_assets(self, book_id: str) -> List[AssetMetadata]: ...

    @abstractmethod
    def delete_asset(self, book_id: str, asset_id: str) -> bool: ...

    @abstractmethod
    def save_validation_report(self, report: ValidationReport) -> ValidationReport: ...

    @abstractmethod
    def get_validation_report(self, book_id: str) -> Optional[ValidationReport]: ...

    @abstractmethod
    def get_project_dir(self, book_id: str) -> Path: ...
