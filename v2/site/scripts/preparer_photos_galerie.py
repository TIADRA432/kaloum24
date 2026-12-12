#!/usr/bin/env python3
"""Prépare un dossier de photos (HEIC d'iPhone, JPEG…) pour l'import de la galerie, HORS de Render.

Pour chaque photo : rotation appliquée, couleurs converties en sRGB, réduction à 2048 px,
JPEG qualité 85 SANS aucune métadonnée. Les positions GPS et dates sont extraites dans
`manifeste.json`, que la page d'admin « Importer des photos (galerie) » sait lire.

    pip install pillow pillow-heif
    python scripts/preparer_photos_galerie.py DOSSIER_ENTREE DOSSIER_SORTIE

Ne jamais committer les photos ni le manifeste : le dépôt est public.
"""
import io
import json
import sys
from datetime import datetime
from pathlib import Path

from PIL import ExifTags, Image, ImageCms, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()
COTE, QUALITE = 2048, 85
EXTENSIONS = {".heic", ".heif", ".jpg", ".jpeg", ".png", ".webp"}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _deg(v, ref):
    if not v or len(v) != 3 or None in (d := [_num(x) for x in v]):
        return None
    r = d[0] + d[1] / 60 + d[2] / 3600
    return -r if str(ref).strip("\x00 ").upper() in ("S", "W") else r


def meta(im):
    exif = im.getexif()
    gps, det = exif.get_ifd(ExifTags.IFD.GPSInfo), exif.get_ifd(ExifTags.IFD.Exif)
    lat, lng = _deg(gps.get(2), gps.get(1)), _deg(gps.get(4), gps.get(3))
    sortie = {"latitude": None, "longitude": None, "precision_m": None, "prise_le": None}
    if lat is not None and lng is not None and (lat, lng) != (0, 0):
        sortie.update(latitude=round(lat, 6), longitude=round(lng, 6))
        if (p := _num(gps.get(31))) is not None:
            sortie["precision_m"] = round(p, 1)
    brut, decalage = det.get(36867) or exif.get(306), det.get(36881) or det.get(36880)
    if brut:
        try:
            iso = datetime.strptime(str(brut)[:19], "%Y:%m:%d %H:%M:%S").isoformat()
            sortie["prise_le"] = iso + (decalage if decalage and len(decalage) == 6 else "")
        except ValueError:
            pass
    return sortie


def convertir(im):
    im = ImageOps.exif_transpose(im)
    if im.mode != "RGB":
        im = im.convert("RGB")
    if icc := im.info.get("icc_profile"):
        try:
            im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                           ImageCms.createProfile("sRGB"), outputMode="RGB")
        except Exception:
            pass
    im.thumbnail((COTE, COTE), Image.Resampling.LANCZOS, reducing_gap=3.0)
    return im


def main(entree, sortie):
    entree, sortie = Path(entree), Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    photos = []
    for f in sorted(p for p in entree.iterdir() if p.suffix.lower() in EXTENSIONS):
        with Image.open(f) as im:
            m = meta(im)
            nom = f.stem + ".jpg"
            convertir(im).save(sortie / nom, "JPEG", quality=QUALITE, optimize=True, progressive=True)
        photos.append({"fichier": nom, "source": f.name, **m})
        print(f"{f.name:16} → {nom:14} {'GPS' if m['latitude'] is not None else 'sans GPS':8} {m['prise_le'] or ''}")
    (sortie / "manifeste.json").write_text(json.dumps({"photos": photos}, ensure_ascii=False, indent=1), "utf-8")
    avec = sum(1 for p in photos if p["latitude"] is not None)
    print(f"\n{len(photos)} photo(s), {avec} avec position, {len(photos) - avec} sans.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
