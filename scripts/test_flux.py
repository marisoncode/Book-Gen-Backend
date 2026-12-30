import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.assets.asset_manager import _try_cloudflare_image  # noqa: E402


async def main() -> None:
    prompt = "a white rabbit in a sunny meadow, wordless illustration, no text"
    img_bytes = await _try_cloudflare_image(prompt=prompt, seed=42)
    if img_bytes:
        out = Path(__file__).resolve().parent / "test_flux_output.png"
        out.write_bytes(img_bytes)
        print("Response type: raw image bytes")
        print("Saved:", out, "Size:", len(img_bytes), "bytes")
    else:
        print("Response: None (image generation failed — see Cloudflare HTTP log above)")


if __name__ == "__main__":
    asyncio.run(main())
