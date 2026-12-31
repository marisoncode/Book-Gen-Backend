from __future__ import annotations

from typing import Any, Dict


def build_illustration_svg(
    kind: str,
    primary_color: str = "#1B7F5C",
    secondary_color: str = "#F59E0B",
    width: int = 520,
    height: int = 320,
) -> str:
    """
    Produces clean, editable vector SVG artwork (no rasterization) for educational pages.
    """
    if kind == "environment_cover":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">
  <rect x="0" y="0" width="{width}" height="{height}" rx="18" fill="#E0F2FE"/>
  <!-- Sun -->
  <circle cx="430" cy="68" r="34" fill="{secondary_color}"/>
  <circle cx="430" cy="68" r="44" fill="{secondary_color}" opacity="0.22"/>
  <!-- Clouds -->
  <g fill="#FFFFFF">
    <ellipse cx="110" cy="62" rx="34" ry="16"/>
    <ellipse cx="135" cy="54" rx="26" ry="18"/>
    <ellipse cx="88" cy="65" rx="22" ry="13"/>
    <ellipse cx="275" cy="48" rx="28" ry="14"/>
    <ellipse cx="295" cy="42" rx="20" ry="14"/>
  </g>
  <!-- Rolling Hills -->
  <path d="M0,235 Q130,175 270,225 T520,210 L520,{height} L0,{height} Z" fill="#86EFAC"/>
  <path d="M0,260 Q180,215 360,255 T520,245 L520,{height} L0,{height} Z" fill="{primary_color}"/>
  <!-- River -->
  <path d="M210,235 Q250,265 230,295 Q215,310 245,320 L315,320 Q285,295 295,265 Q305,245 270,230 Z" fill="#38BDF8"/>
  <!-- Big Leafy Tree -->
  <rect x="78" y="160" width="22" height="90" rx="5" fill="#92400E"/>
  <circle cx="89" cy="140" r="42" fill="#15803D"/>
  <circle cx="62" cy="155" r="28" fill="#16A34A"/>
  <circle cx="116" cy="154" r="29" fill="#22C55E"/>
  <!-- Birds -->
  <path d="M190,95 Q198,86 206,95 Q214,86 222,95" fill="none" stroke="#1E293B" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M238,78 Q245,71 252,78 Q259,71 266,78" fill="none" stroke="#1E293B" stroke-width="2" stroke-linecap="round"/>
  <!-- Flowers -->
  <circle cx="155" cy="278" r="6" fill="#F43F5E"/>
  <circle cx="155" cy="278" r="2.5" fill="#FACC15"/>
  <circle cx="385" cy="275" r="6" fill="#F97316"/>
  <circle cx="385" cy="275" r="2.5" fill="#FDE047"/>
  <!-- Explorer Child -->
  <circle cx="365" cy="205" r="14" fill="#FDBA74"/>
  <path d="M351,202 Q365,184 379,202" fill="#78350F"/>
  <rect x="353" y="220" width="24" height="30" rx="7" fill="#2563EB"/>
  <circle cx="360" cy="204" r="2" fill="#1E293B"/>
  <circle cx="370" cy="204" r="2" fill="#1E293B"/>
  <path d="M360,210 Q365,214 370,210" fill="none" stroke="#1E293B" stroke-width="1.8" stroke-linecap="round"/>
</svg>"""

    if kind in ("what_is_environment", "nature_park"):
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">
  <rect x="0" y="0" width="{width}" height="{height}" rx="14" fill="#F0F9FF"/>
  <circle cx="72" cy="58" r="26" fill="{secondary_color}"/>
  <path d="M0,220 Q160,185 320,215 T520,205 L520,{height} L0,{height} Z" fill="#BBF7D0"/>
  <path d="M0,255 Q240,235 520,255 L520,{height} L0,{height} Z" fill="#4ADE80"/>
  <!-- Pond -->
  <ellipse cx="380" cy="272" rx="95" ry="28" fill="#38BDF8" stroke="#0284C7" stroke-width="2"/>
  <!-- Tree -->
  <rect x="108" y="138" width="18" height="96" rx="4" fill="#78350F"/>
  <circle cx="117" cy="118" r="38" fill="{primary_color}"/>
  <circle cx="90" cy="134" r="24" fill="#22C55E"/>
  <circle cx="144" cy="134" r="24" fill="#16A34A"/>
  <!-- Labels inside scene -->
  <rect x="42" y="92" width="54" height="20" rx="6" fill="#FFFFFF" stroke="{primary_color}" stroke-width="1.5"/>
  <text x="69" y="106" font-family="Segoe UI, Arial" font-size="11" font-weight="bold" text-anchor="middle" fill="#1E293B">Sun</text>
  <rect x="195" y="75" width="54" height="20" rx="6" fill="#FFFFFF" stroke="#0284C7" stroke-width="1.5"/>
  <text x="222" y="89" font-family="Segoe UI, Arial" font-size="11" font-weight="bold" text-anchor="middle" fill="#1E293B">Air</text>
  <rect x="350" y="262" width="60" height="20" rx="6" fill="#FFFFFF" stroke="#0284C7" stroke-width="1.5"/>
  <text x="380" y="276" font-family="Segoe UI, Arial" font-size="11" font-weight="bold" text-anchor="middle" fill="#1E293B">Water</text>
  <rect x="180" y="268" width="64" height="20" rx="6" fill="#FFFFFF" stroke="{primary_color}" stroke-width="1.5"/>
  <text x="212" y="282" font-family="Segoe UI, Arial" font-size="11" font-weight="bold" text-anchor="middle" fill="#1E293B">Soil</text>
</svg>"""

    if kind == "maya_sapling_story":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">
  <rect x="0" y="0" width="{width}" height="{height}" rx="14" fill="#FEFCE8"/>
  <path d="M0,235 Q260,210 520,235 L520,{height} L0,{height} Z" fill="#86EFAC"/>
  <!-- Soil Mound & Sapling -->
  <ellipse cx="265" cy="252" rx="45" ry="14" fill="#92400E"/>
  <path d="M265,248 L265,195" stroke="#15803D" stroke-width="4" stroke-linecap="round"/>
  <ellipse cx="250" cy="210" rx="14" ry="8" transform="rotate(-25 250 210)" fill="#22C55E"/>
  <ellipse cx="280" cy="205" rx="14" ry="8" transform="rotate(25 280 205)" fill="#16A34A"/>
  <!-- Maya -->
  <circle cx="155" cy="162" r="18" fill="#FDBA74"/>
  <path d="M137,158 Q155,134 173,158" fill="#451A03"/>
  <rect x="140" y="182" width="30" height="46" rx="8" fill="#EC4899"/>
  <line x1="170" y1="196" x2="205" y2="210" stroke="#FDBA74" stroke-width="6" stroke-linecap="round"/>
  <!-- Watering Can -->
  <rect x="202" y="202" width="26" height="20" rx="4" fill="#0284C7"/>
  <line x1="228" y1="210" x2="246" y2="200" stroke="#0284C7" stroke-width="4" stroke-linecap="round"/>
  <!-- Pip the Robin on Bench -->
  <rect x="355" y="205" width="95" height="12" rx="3" fill="#B45309"/>
  <rect x="368" y="217" width="8" height="28" fill="#78350F"/>
  <rect x="430" y="217" width="8" height="28" fill="#78350F"/>
  <ellipse cx="395" cy="194" rx="14" ry="10" fill="#78350F"/>
  <ellipse cx="392" cy="196" rx="8" ry="6" fill="#F97316"/>
  <circle cx="404" cy="188" r="7" fill="#78350F"/>
  <polygon points="410,187 418,190 410,192" fill="#FACC15"/>
</svg>"""

    if kind == "nature_coloring_scene":
        # Clean black-and-white line art with large open coloring regions and NO gray fills
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">
  <rect x="2" y="2" width="{width - 4}" height="{height - 4}" rx="12" fill="#FFFFFF" stroke="#111827" stroke-width="2.5"/>
  <!-- Sun -->
  <circle cx="430" cy="64" r="30" fill="none" stroke="#111827" stroke-width="2.5"/>
  <line x1="430" y1="20" x2="430" y2="30" stroke="#111827" stroke-width="2.5"/>
  <line x1="430" y1="98" x2="430" y2="108" stroke="#111827" stroke-width="2.5"/>
  <line x1="386" y1="64" x2="396" y2="64" stroke="#111827" stroke-width="2.5"/>
  <line x1="464" y1="64" x2="474" y2="64" stroke="#111827" stroke-width="2.5"/>
  <!-- Cloud -->
  <path d="M90,78 C72,78 65,58 82,52 C88,34 118,34 126,50 C142,50 146,78 124,78 Z" fill="none" stroke="#111827" stroke-width="2.5"/>
  <!-- Hills -->
  <path d="M2,235 Q150,185 300,235 T518,225" fill="none" stroke="#111827" stroke-width="2.5"/>
  <!-- Tree -->
  <rect x="115" y="150" width="26" height="82" fill="none" stroke="#111827" stroke-width="2.5"/>
  <circle cx="128" cy="122" r="42" fill="#FFFFFF" stroke="#111827" stroke-width="2.5"/>
  <!-- Large Flower -->
  <line x1="330" y1="228" x2="330" y2="165" stroke="#111827" stroke-width="2.5"/>
  <circle cx="330" cy="150" r="12" fill="#FFFFFF" stroke="#111827" stroke-width="2.5"/>
  <circle cx="330" cy="128" r="12" fill="none" stroke="#111827" stroke-width="2.2"/>
  <circle cx="352" cy="150" r="12" fill="none" stroke="#111827" stroke-width="2.2"/>
  <circle cx="308" cy="150" r="12" fill="none" stroke="#111827" stroke-width="2.2"/>
  <circle cx="330" cy="172" r="12" fill="none" stroke="#111827" stroke-width="2.2"/>
  <!-- Butterfly -->
  <ellipse cx="245" cy="115" rx="4" ry="14" fill="none" stroke="#111827" stroke-width="2.2"/>
  <ellipse cx="232" cy="110" rx="12" ry="9" fill="none" stroke="#111827" stroke-width="2.2"/>
  <ellipse cx="258" cy="110" rx="12" ry="9" fill="none" stroke="#111827" stroke-width="2.2"/>
</svg>"""

    # Clean, theme-tinted 4-step Learning Flow banner (replaces generic geometric shapes)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">
  <rect x="0" y="0" width="{width}" height="{height}" rx="18" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.6"/>
  <text x="{width // 2}" y="52" font-family="Fredoka, Segoe UI, Arial" font-size="18" font-weight="700" text-anchor="middle" fill="{primary_color}">How You Will Learn</text>
  <line x1="90" y1="158" x2="430" y2="158" stroke="{primary_color}" stroke-width="4" stroke-dasharray="7,6" opacity="0.45"/>
  <g transform="translate(82,158)">
    <circle r="38" fill="#FFFFFF" stroke="{primary_color}" stroke-width="3.5"/>
    <text y="-6" font-family="Fredoka, Arial" font-size="22" font-weight="800" text-anchor="middle" fill="{primary_color}">1</text>
    <text y="14" font-family="Andika, Arial" font-size="12" font-weight="700" text-anchor="middle" fill="#1E293B">Explore</text>
    <text y="62" font-family="Andika, Arial" font-size="10.5" text-anchor="middle" fill="#475569">Stories &amp; ideas</text>
  </g>
  <g transform="translate(200,158)">
    <circle r="38" fill="#FFFFFF" stroke="{secondary_color}" stroke-width="3.5"/>
    <text y="-6" font-family="Fredoka, Arial" font-size="22" font-weight="800" text-anchor="middle" fill="{secondary_color}">2</text>
    <text y="14" font-family="Andika, Arial" font-size="12" font-weight="700" text-anchor="middle" fill="#1E293B">Model</text>
    <text y="62" font-family="Andika, Arial" font-size="10.5" text-anchor="middle" fill="#475569">Visual examples</text>
  </g>
  <g transform="translate(320,158)">
    <circle r="38" fill="#FFFFFF" stroke="#0D9488" stroke-width="3.5"/>
    <text y="-6" font-family="Fredoka, Arial" font-size="22" font-weight="800" text-anchor="middle" fill="#0D9488">3</text>
    <text y="14" font-family="Andika, Arial" font-size="12" font-weight="700" text-anchor="middle" fill="#1E293B">Practice</text>
    <text y="62" font-family="Andika, Arial" font-size="10.5" text-anchor="middle" fill="#475569">Try it yourself</text>
  </g>
  <g transform="translate(438,158)">
    <circle r="38" fill="{primary_color}" stroke="{primary_color}" stroke-width="3.5"/>
    <text y="-6" font-family="Fredoka, Arial" font-size="22" font-weight="800" text-anchor="middle" fill="#FFFFFF">4</text>
    <text y="14" font-family="Andika, Arial" font-size="12" font-weight="700" text-anchor="middle" fill="#FFFFFF">Check</text>
    <text y="62" font-family="Andika, Arial" font-size="10.5" text-anchor="middle" fill="#475569">Reflect &amp; share</text>
  </g>
  <rect x="130" y="254" width="260" height="32" rx="16" fill="{secondary_color}" opacity="0.16"/>
  <text x="{width // 2}" y="275" font-family="Andika, Segoe UI, Arial" font-size="12" font-weight="700" text-anchor="middle" fill="#1E293B">Read  ·  Build  ·  Solve  ·  Share</text>
</svg>"""


def build_diagram_svg(
    diagram_data: Dict[str, Any],
    primary_color: str = "#1B7F5C",
    secondary_color: str = "#0284C7",
    width: int = 580,
    height: int = 420,
) -> str:
    """Renders a clean, editable vector diagram from structured diagram_data with wrapped text."""
    import textwrap

    center_label = str(diagram_data.get("center", "Core Topic")).strip()
    branches = diagram_data.get("branches", []) or []
    has_items = any(isinstance(b, dict) and len(b.get("items") or []) > 0 for b in branches)
    if not has_items:
        return ""
    left_branch = branches[0]
    right_branch = branches[1] if len(branches) > 1 else {"group": "", "color": secondary_color, "items": []}

    left_color = str(left_branch.get("color", primary_color))
    right_color = str(right_branch.get("color", secondary_color))

    # Auto-size center pill width & font so title never overflows
    center_font = 15 if len(center_label) <= 28 else 12.5
    pill_w = min(460, max(220, int(len(center_label) * (center_font * 0.62) + 44)))
    pill_x = (width - pill_w) // 2

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">',
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="14" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5"/>',
        # Connectors from center pill to left/right headers
        f'<line x1="290" y1="64" x2="145" y2="96" stroke="{left_color}" stroke-width="2.8"/>',
        f'<line x1="290" y1="64" x2="435" y2="96" stroke="{right_color}" stroke-width="2.8"/>',
        # Center node
        f'<rect x="{pill_x}" y="18" width="{pill_w}" height="46" rx="23" fill="{primary_color}"/>',
        f'<text x="290" y="46" font-family="Trebuchet MS, Arial" font-size="{center_font}" font-weight="bold" text-anchor="middle" fill="#FFFFFF">{_esc(center_label[:46])}</text>',
        # Left group header
        f'<rect x="28" y="94" width="234" height="34" rx="10" fill="{left_color}"/>',
        f'<text x="145" y="116" font-family="Trebuchet MS, Arial" font-size="13.5" font-weight="bold" text-anchor="middle" fill="#FFFFFF">{_esc(str(left_branch.get("group", ""))[:28])}</text>',
        # Right group header
        f'<rect x="318" y="94" width="234" height="34" rx="10" fill="{right_color}"/>',
        f'<text x="435" y="116" font-family="Trebuchet MS, Arial" font-size="13.5" font-weight="bold" text-anchor="middle" fill="#FFFFFF">{_esc(str(right_branch.get("group", ""))[:28])}</text>',
    ]

    def _render_branch_items(items: List[Dict[str, Any]], box_x: int, spine_x: int, color: str) -> None:
        clipped = items[:3]
        if clipped:
            last_y = 144 + (len(clipped) - 1) * 86 + 36
            parts.append(f'<line x1="{spine_x}" y1="128" x2="{spine_x}" y2="{last_y}" stroke="{color}" stroke-width="2" opacity="0.5"/>')
        for idx, item in enumerate(clipped):
            y = 144 + idx * 86
            tick_x = box_x if spine_x < box_x else box_x + 234
            parts.append(f'<line x1="{spine_x}" y1="{y + 36}" x2="{tick_x}" y2="{y + 36}" stroke="{color}" stroke-width="2" opacity="0.5"/>')
            parts.append(f'<rect x="{box_x}" y="{y}" width="234" height="78" rx="10" fill="#FFFFFF" stroke="{color}" stroke-width="1.8"/>')
            lbl = str(item.get("label", "")).strip()
            parts.append(
                f'<text x="{box_x + 117}" y="{y + 20}" font-family="Segoe UI, Arial" font-size="12" font-weight="bold" text-anchor="middle" fill="#0F172A">{_esc(lbl[:32])}</text>'
            )
            detail = str(item.get("detail", "")).strip()
            d_lines = textwrap.wrap(detail, width=38)[:3]
            for li, dl in enumerate(d_lines):
                parts.append(
                    f'<text x="{box_x + 117}" y="{y + 37 + li * 12}" font-family="Segoe UI, Arial" font-size="9.5" text-anchor="middle" fill="#475569">{_esc(dl)}</text>'
                )

    _render_branch_items(left_branch.get("items", []), box_x=28, spine_x=16, color=left_color)
    _render_branch_items(right_branch.get("items", []), box_x=318, spine_x=564, color=right_color)

    parts.append("</svg>")
    return "\n".join(parts)


def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
