"""Optional storefront decoration. No business operation depends on image files."""

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)
ROLES = ("catalog", "front", "back", "detail")


def mapping(value):
    return value if isinstance(value, dict) else {}


def decorate_catalog(data: dict, frontend: Path) -> dict:
    """Decorate a fresh catalog projection in place. Fail closed per missing asset."""
    try:
        manifest = mapping(json.loads((frontend / "media-manifest.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        log.warning("Storefront media manifest unavailable; serving catalog without photos")
        manifest = {}

    def asset(entry):
        if not isinstance(entry, dict) or not all(
            isinstance(entry.get(k), str) and entry[k] for k in ("path", "source", "license")
        ):
            return None
        try:
            relative = Path(entry["path"])
            if relative.is_absolute() or ".." in relative.parts:
                return None
            path = (frontend / relative).resolve()
            if (
                (frontend / "assets").resolve() not in path.parents
                or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".avif")
                or not path.is_file()
            ):
                return None
            return "/static/" + path.relative_to(frontend.resolve()).as_posix()
        except (OSError, ValueError, RuntimeError):
            return None

    entries = mapping(manifest.get("products"))
    for p in data["products"]:
        entry = mapping(entries.get(p["id"]))
        variants = mapping(entry.get("variants"))
        p["media"] = {k: asset(entry.get(k)) for k in ROLES}
        p["media"]["variants"] = {
            str(i): {k: asset(mapping(variants.get(color["en"])).get(k)) for k in ROLES}
            for i, color in enumerate(p["colors"])
        }
        p["media"]["features"] = {k: asset(v) for k, v in mapping(entry.get("features")).items()}
    home = mapping(manifest.get("home"))
    data["presentation"] = {
        section: {k: asset(v) for k, v in mapping(home.get(section)).items()}
        for section in ("heroes", "categories", "editorial")
    }
    data["presentation"]["category_pages"] = {
        k: asset(v) for k, v in mapping(manifest.get("category_pages")).items()
    }
    return data
