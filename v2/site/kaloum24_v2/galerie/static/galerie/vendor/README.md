# Bibliothèques tierces de la galerie (copiées telles quelles depuis npm, 2026-12-12)

| Bibliothèque | Version | Licence | Fichiers |
|---|---|---|---|
| Leaflet | 1.9.4 | BSD-2-Clause | `leaflet/` |
| Leaflet.markercluster | 2.0.0 | MIT | `markercluster/leaflet.markercluster-global.js` |
| PhotoSwipe | 5.4.4 | MIT | `photoswipe/` (build UMD) |
| exifr | 7.1.3 | MIT | `exifr/exifr.lite.umd.js` (JPEG + HEIC) |
| Compressor.js | 1.4.0 | MIT | `compressorjs/compressor.min.js` |

Seule modification : suppression des lignes `sourceMappingURL` (les `.map` ne sont pas livrés et
`ManifestStaticFilesStorage` refuserait une référence vers un fichier absent).
Pour mettre à jour : remplacer le fichier par celui du paquet npm, refaire cette suppression.
