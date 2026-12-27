"""Génération de codes de suivi anonymes (K24-XXXXXXXX) pour les contributions."""
import secrets


def nouveau_code_suivi():
    return f"K24-{secrets.token_hex(4).upper()}"
