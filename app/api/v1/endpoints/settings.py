from fastapi import APIRouter
from app.core.config import settings

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/providers")
def get_provider_status():
    return {
        "text_providers": [
            {
                "id": "gemini",
                "name": "Google Gemini",
                "configured": bool(settings.GEMINI_API_KEY.strip()),
                "default_model": settings.DEFAULT_GEMINI_MODEL,
                "models": ["gemini-2.0-flash", "gemini-2.5-flash", "gemini-1.5-pro"],
                "paid_only": False,
            },
            {
                "id": "groq",
                "name": "Groq (Primary + Failover Key)",
                "configured": bool(settings.GROQ_API_KEY.strip() or settings.GROQ_API_KEY_2.strip()),
                "default_model": settings.DEFAULT_GROQ_MODEL,
                "models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
                "paid_only": False,
            },
            {
                "id": "azure_openai",
                "name": "Azure OpenAI (Fallback)",
                "configured": bool(
                    settings.AZURE_OPENAI_ENDPOINT.strip()
                    and settings.AZURE_OPENAI_API_KEY.strip()
                ),
                "default_model": settings.AZURE_OPENAI_MODEL,
                "models": [settings.AZURE_OPENAI_MODEL],
                "paid_only": False,
            },
            {
                "id": "local",
                "name": "Local Structured Educational Engine (Fallback)",
                "configured": True,
                "default_model": "builtin-educational-v1",
                "models": ["builtin-educational-v1"],
                "paid_only": False,
            },
        ],
        "image_providers": [
            {
                "id": "cloudflare",
                "name": "Cloudflare Workers AI (2-Account Failover)",
                "configured": bool(
                    (settings.CLOUDFLARE_API_TOKEN.strip() and settings.CLOUDFLARE_ACCOUNT_ID.strip())
                    or (settings.CLOUDFLARE_API_TOKEN_2.strip() and settings.CLOUDFLARE_ACCOUNT_ID_2.strip())
                ),
                "default_model": settings.DEFAULT_CLOUDFLARE_IMAGE_MODEL,
                "paid_only": False,
            },
            {
                "id": "replicate",
                "name": "Replicate (Optional)",
                "configured": bool(settings.REPLICATE_API_TOKEN.strip()),
                "default_model": "black-forest-labs/flux-schnell",
                "paid_only": True,
            },
            {
                "id": "svg_fallback",
                "name": "Programmatic SVG Illustration Engine",
                "configured": True,
                "default_model": "svg-vector-v1",
                "paid_only": False,
            },
        ],
    }
