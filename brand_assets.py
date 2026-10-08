"""Validation and small, metadata-free WebP assets for a business visual kit."""

from __future__ import annotations

import hashlib
import io
import re
from collections import Counter
from collections.abc import Mapping

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_BYTES = 3 * 1024 * 1024
MAX_PIXELS = 20_000_000
MAX_SIDE = 1920
_HEX = re.compile(r"#[0-9A-Fa-f]{6}\Z")
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_FORMATS = {"JPEG", "PNG", "WEBP"}


def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _luminance(color: str) -> float:
    def channel(value: int) -> float:
        value /= 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    red, green, blue = _rgb(color)
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def contrast(first: str, second: str) -> float:
    """WCAG contrast ratio for six-digit HEX colors."""
    if not all(isinstance(color, str) and _HEX.fullmatch(color) for color in (first, second)):
        raise ValueError("Cor inválida; use HEX de seis dígitos.")
    light, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def readable_accent(accent: str, surfaces: tuple[str, ...]) -> str:
    """Keep the hue while making links readable over all supplied surfaces."""
    if all(contrast(accent, surface) >= 4.5 for surface in surfaces):
        return accent.upper()
    red, green, blue = _rgb(accent)
    target = (0, 0, 0) if sum(_luminance(surface) for surface in surfaces) / len(surfaces) > 0.5 else (255, 255, 255)
    for step in range(1, 21):
        fraction = step / 20
        candidate = "#" + "".join(f"{round(value * (1 - fraction) + goal * fraction):02X}" for value, goal in zip((red, green, blue), target))
        if all(contrast(candidate, surface) >= 4.5 for surface in surfaces):
            return candidate
    grays = (f"#{value:02X}{value:02X}{value:02X}" for value in range(256))
    readable = [color for color in grays if all(contrast(color, surface) >= 4.5 for surface in surfaces)]
    if readable:
        return min(readable, key=lambda color: sum(abs(first - second) for first, second in zip(_rgb(color), (red, green, blue))))
    raise ValueError("A paleta não permite destaque legível sobre fundo e painel.")


def _palette(value: object, *, suggested: bool = False) -> dict[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError("Paleta visual inválida.")
    palette: dict[str, object] = {}
    for key in ("background", "text", "accent", "panel"):
        color = value.get(key)
        if not isinstance(color, str) or not _HEX.fullmatch(color):
            raise ValueError(f"Cor {key} inválida; use HEX de seis dígitos.")
        palette[key] = color.upper()
    confirmed = value.get("confirmed", False)
    if type(confirmed) is not bool or (suggested and confirmed):
        raise ValueError("Confirmação da paleta inválida.")
    palette["confirmed"] = confirmed
    if contrast(palette["text"], palette["background"]) < 4.5 or contrast(palette["text"], palette["panel"]) < 4.5:
        raise ValueError("Texto da paleta sem contraste suficiente.")
    return palette


def normalize_visual(value: object) -> dict[str, object]:
    """Validate an optional JSON visual kit without trusting reference URLs."""
    if value is None:
        value = {}
    if not isinstance(value, Mapping):
        raise ValueError("Kit visual inválido.")
    raw_assets = value.get("assets", [])
    raw_selection = value.get("selection", {})
    if not isinstance(raw_assets, list) or not isinstance(raw_selection, Mapping):
        raise ValueError("Assets ou seleção visual inválidos.")
    assets = []
    by_id = {}
    for raw in raw_assets:
        if not isinstance(raw, Mapping):
            raise ValueError("Asset visual inválido.")
        asset = {}
        for key in ("id", "kind", "mime", "hash", "alt", "identity_evidence", "permission_evidence", "source_url", "reference_url", "storage_key"):
            field = raw.get(key, "")
            if not isinstance(field, str):
                raise ValueError(f"Campo {key} do asset inválido.")
            asset[key] = field.strip()
        asset_id = asset["id"]
        if not asset_id or len(asset_id) > 128 or asset_id in by_id:
            raise ValueError("ID de asset ausente ou duplicado.")
        if asset["kind"] not in ("logo", "photo"):
            raise ValueError("Tipo de asset inválido.")
        for key in ("width", "height"):
            field = raw.get(key, 0)
            if type(field) is not int or field < 0 or field > MAX_PIXELS:
                raise ValueError(f"Dimensão {key} inválida.")
            asset[key] = field
        if bool(asset["width"]) != bool(asset["height"]) or asset["width"] * asset["height"] > MAX_PIXELS:
            raise ValueError("Dimensões do asset inválidas.")
        if asset["mime"] and asset["mime"] != "image/webp":
            raise ValueError("Formato processado inválido.")
        if asset["hash"] and not _HASH.fullmatch(asset["hash"]):
            raise ValueError("Hash do asset inválido.")
        if asset["storage_key"] and asset["storage_key"] != f'{asset["hash"]}.webp':
            raise ValueError("Chave do asset inválida.")
        for key in ("identity_confirmed", "permission_confirmed"):
            flag = raw.get(key, False)
            if type(flag) is not bool:
                raise ValueError(f"Confirmação {key} inválida.")
            asset[key] = flag
        assets.append(asset)
        by_id[asset_id] = asset

    logo = raw_selection.get("logo", "")
    cover = raw_selection.get("cover", "")
    gallery = raw_selection.get("gallery", [])
    if not isinstance(logo, str) or not isinstance(cover, str) or not isinstance(gallery, list) or any(not isinstance(item, str) for item in gallery):
        raise ValueError("Seleção visual inválida.")
    if len(gallery) > 6 or len(set(gallery)) != len(gallery):
        raise ValueError("A galeria aceita até seis fotos únicas.")
    photos = set(gallery + ([cover] if cover else []))
    if len(photos) > 6:
        raise ValueError("Selecione no máximo seis fotos, incluindo a capa.")
    if logo and logo in photos:
        raise ValueError("O logo não pode ser selecionado como foto.")
    for asset_id in ([logo] if logo else []) + list(photos):
        asset = by_id.get(asset_id)
        if asset is None:
            raise ValueError("Seleção aponta para asset inexistente.")
        if asset["kind"] != ("logo" if asset_id == logo else "photo"):
            raise ValueError("Tipo de imagem incompatível com a seleção.")
        if not (asset["identity_confirmed"] and asset["identity_evidence"] and asset["permission_confirmed"] and asset["permission_evidence"]):
            raise ValueError("Imagem selecionada exige identidade e autorização comprovadas.")
        if not (asset["width"] and asset["height"] and asset["mime"] == "image/webp" and asset["hash"] and asset["storage_key"] and asset["alt"]):
            raise ValueError("Imagem selecionada precisa de arquivo processado e texto alternativo.")
        if asset_id == cover and (asset["width"] < 800 or asset["height"] < 450):
            raise ValueError("A capa precisa de pelo menos 800 × 450 pixels; use a foto menor na galeria.")
    normalized: dict[str, object] = {"assets": assets, "selection": {"logo": logo, "cover": cover, "gallery": gallery}}
    if "palette" in value:
        normalized["palette"] = _palette(value["palette"])
    if "palette_suggestion" in value:
        normalized["palette_suggestion"] = _palette(value["palette_suggestion"], suggested=True)
    return normalized


def selected_assets(visual: object) -> dict[str, object]:
    """Return only active assets after the full authorization checks."""
    kit = normalize_visual(visual)
    by_id = {asset["id"]: asset for asset in kit["assets"]}
    selection = kit["selection"]
    return {
        "logo": by_id.get(selection["logo"]),
        "cover": by_id.get(selection["cover"]),
        "gallery": [by_id[asset_id] for asset_id in selection["gallery"]],
    }


def _suggest_palette(image: Image.Image) -> dict[str, object]:
    miniature = image.copy()
    miniature.thumbnail((96, 96))
    colors = Counter()
    for red, green, blue, alpha in miniature.convert("RGBA").get_flattened_data():
        if alpha >= 224:
            colors[(red // 32 * 32 + 16, green // 32 * 32 + 16, blue // 32 * 32 + 16)] += 1
    candidates = [(rgb, count) for rgb, count in colors.items() if max(rgb) - min(rgb) >= 24 and 20 < sum(rgb) / 3 < 235]
    rgb = max(candidates, key=lambda item: item[1] * (1 + (max(item[0]) - min(item[0])) / 255))[0] if candidates else (49, 91, 80)
    accent = "#" + "".join(f"{part:02X}" for part in rgb)
    background, panel, text = "#F7F5F0", "#ECE7DD", "#202821"
    return {"background": background, "text": text, "accent": readable_accent(accent, (background, panel)), "panel": panel, "confirmed": False}


def suggest_palette(raw: bytes) -> dict[str, object]:
    """Suggest readable colors from an uploaded static image, without confirming them."""
    _, metadata = process_image(raw)
    return metadata["palette_suggestion"]


def process_image(raw: bytes) -> tuple[bytes, dict[str, object]]:
    """Validate and re-encode an upload as a bounded, metadata-free WebP."""
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_BYTES:
        raise ValueError("Imagem vazia ou maior que 3 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in _FORMATS:
                raise ValueError("Use JPEG, PNG ou WebP estático.")
            if getattr(source, "is_animated", False) or getattr(source, "n_frames", 1) != 1:
                raise ValueError("Imagens animadas não são aceitas.")
            width, height = source.size
            if width < 1 or height < 1 or width * height > MAX_PIXELS:
                raise ValueError("Imagem acima do limite de 20 milhões de pixels.")
            source_format = source.format
            source.load()
            image = ImageOps.exif_transpose(source)
            image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
            suggestion = _suggest_palette(image)
            image = image.convert("RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB")
            # A new image omits EXIF/XMP/ICC even if the input carried location data.
            clean = Image.new(image.mode, image.size)
            clean.paste(image)
            output = io.BytesIO()
            clean.save(output, format="WEBP", quality=82, method=4)
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Imagem inválida ou corrompida.") from exc
    content = output.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    return content, {
        "width": clean.width,
        "height": clean.height,
        "mime": "image/webp",
        "hash": digest,
        "storage_key": f"{digest}.webp",
        "original_format": source_format,
        "palette_suggestion": suggestion,
    }
