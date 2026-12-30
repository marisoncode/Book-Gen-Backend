from fastapi import APIRouter
from app.api.v1.endpoints import (
    assets,
    books,
    gallery,
    generation,
    health,
    illustrator,
    indesign,
    jobs,
    outline,
    pages,
    settings,
    sources,
    storybook,
    themes,
    validation,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(books.router)
api_router.include_router(gallery.router)
api_router.include_router(sources.router)
api_router.include_router(sources.preview_router)
api_router.include_router(outline.router)
api_router.include_router(generation.router)
api_router.include_router(pages.router)
api_router.include_router(assets.router)
api_router.include_router(themes.router)
api_router.include_router(validation.router)
api_router.include_router(illustrator.router)
api_router.include_router(indesign.router)
api_router.include_router(settings.router)
api_router.include_router(jobs.router)
api_router.include_router(storybook.router)
