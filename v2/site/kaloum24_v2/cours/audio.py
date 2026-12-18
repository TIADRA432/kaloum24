"""Contrôle d'un enregistrement envoyé par la page « studio ».

Le navigateur envoie du WAV mono 16 bits déjà coupé (studio.js) : lisible sur tous les téléphones, et
assez simple pour être vérifié ici avec la bibliothèque standard."""
import io
import wave

POIDS_MAX = 600 * 1024
DUREE_MAX_MS = 6000
DUREE_MAX_PHRASE_MS = 12000
DUREE_MIN_MS = 150


class AudioRefuse(ValueError):
    """Message affichable tel quel à la personne qui enregistre."""


def verifier_wav(fichier, phrase=False):
    """Renvoie (octets, durée en ms) ou lève AudioRefuse. Une phrase peut durer plus longtemps qu'un mot."""
    trop_long = f"Enregistrement trop long. Dis seulement {'la phrase' if phrase else 'le mot'}."
    if fichier is None:
        raise AudioRefuse("Aucun enregistrement reçu. Recommence.")
    if fichier.size > POIDS_MAX:
        raise AudioRefuse(trop_long)
    octets = fichier.read()
    try:
        with wave.open(io.BytesIO(octets)) as w:
            canaux, largeur, cadence, trames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
    except (wave.Error, EOFError) as e:
        raise AudioRefuse("Ce fichier n'est pas un enregistrement lisible. Recommence.") from e
    if canaux != 1 or largeur != 2 or not 8000 <= cadence <= 48000:
        raise AudioRefuse("Format d'enregistrement inattendu. Recharge la page et recommence.")
    if len(octets) < 44 + trames * 2:
        raise AudioRefuse("Enregistrement incomplet. Recommence.")
    duree = round(trames * 1000 / cadence)
    if duree < DUREE_MIN_MS:
        raise AudioRefuse("Rien n'a été entendu. Rapproche le téléphone et recommence.")
    if duree > (DUREE_MAX_PHRASE_MS if phrase else DUREE_MAX_MS):
        raise AudioRefuse(trop_long)
    return octets, duree
