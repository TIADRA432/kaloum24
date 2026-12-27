# Protocole Éthique de Collecte Orale (FPIC) et Gouvernance Culturelle — Pulaar Pandialectal

> Cadre opérationnel et juridique régissant les tables `pdl_gov_fpic_consent`, `pdl_gov_validation_review`, `pdl_media_audio` et `pdl_ped_cultural_node`.
> **Règle absolue :** Aucun enregistrement vocal ni contenu culturel oral ne peut atteindre le statut `published` sans preuve de consentement FPIC actif en coffre privé et double validation humaine distincte (linguistique + culturelle).

---

## 1. Principes éthiques non négociables

1. **Information préalable dans la langue comprise par le déposant** (Pulaar/Fulfulde, Français ou Anglais) avant toute prise de son.
2. **Consentement libre, éclairé, préalable et granulaire (FPIC bimodal)** : contrat écrit signé **et/ou** enregistrement audio horodaté du consentement oral (indispensable pour garantir les droits des conteurs et anciens non-lecteurs en alphabet latin), archivé dans un coffre privé chiffré (jamais exposé publiquement).
3. **Compensation ou rémunération définie à l’avance** : forfait horaire ou à l’œuvre convenu et versé **avant ou à l’issue immédiate de la séance**, indépendamment de la sélection finale de l’enregistrement (`compensation_agreed_beforehand = True`).
4. **Interdiction par défaut du clonage vocal / TTS** : `tts_cloning_granted` est fixé à `False` par défaut sur toutes les licences et tous les bordereaux FPIC.
5. **Non-essentialisme culturel** : les notions du *Pulaagu / Pulaaku* (*munyal*, *hakkiilo / hakkille*, *semteende / kersa / yaage*) et les traditions orales (*cifti, banndol, taali, taariindi*) sont toujours situées dans leur région, leur communauté et leur contexte social, sans jamais ériger un parler ou un mode de vie en norme supérieure.

---

## 2. Script type d’information préalable et de consentement oral / écrit

### A. Texte d’information préalable (lu et remis au contributeur)
> *« Nous enregistrons aujourd’hui votre voix / votre récit dans le cadre du projet éducatif **Pulaar Pandialectal**, qui aide les apprenants sur téléphone et sur ordinateur (y compris hors connexion Internet) à apprendre le Pulaar / Fulfulde et à découvrir ses traditions orales. La participation est entièrement libre. Une compensation forfaitaire convenue de [MONTANT / NATURE] vous est acquise pour cette séance. Vous choisissez librement comment votre nom et votre région seront mentionnés, et quelles utilisations vous autorisez ou refusez. Vous pourrez demander à tout moment la modification de votre mention ou le retrait de votre enregistrement. »*

### B. Bordereau des 4 autorisations granulaires (aucune case précochée)
- `[ ]` **1. Diffusion pédagogique dans l’application (Web & Mobile hors ligne)** (`app_distribution_granted`) : écoute par les apprenants dans les leçons, le module Comparer ou l’Arbre culturel.
- `[ ]` **2. Partage dans un corpus linguistique ouvert de recherche** (`open_corpus_granted`) : publication documentée pour les chercheurs et enseignants sous la licence choisie ci-dessous.
- `[ ]` **3. Entraînement de modèles d’aide à la reconnaissance vocale (ASR)** (`asr_training_granted`) : amélioration d’outils de transcription automatique de la variété enregistrée.
- `[ ]` **4. Synthèse vocale / TTS (désactivé et déconseillé par défaut)** (`tts_cloning_granted`) : génération d’une voix artificielle inspirée de cet enregistrement.

### C. Choix du mode d’attribution (`attribution_mode`)
1. `named` : Nom complet + région/communauté souhaitée ;
2. `pseudonym` : Nom d’artiste ou pseudonyme choisi ;
3. `community_collective` : Attribution collective (ex. *« Locutrice de la communauté de Podor »*) + `region_publishable = True/False` ;
4. `anonymous_by_request` : Aucun nom public affiché (identité conservée uniquement dans le registre contractuel privé pour la gestion des droits).

### D. Choix parmi les 3 régimes de licence standardisés (`pdl_gov_license`)
- **`CC-BY-4.0`** : Réutilisation ouverte autorisée avec obligation d’attribution.
- **`CC-BY-NC-SA-4.0`** : Partage pédagogique et scientifique non commercial uniquement, partage à l’identique.
- **`APP-EDU-RESTRICTED-1.0`** : Licence contractuelle restreignant l’usage à la seule application *Pulaar Pandialectal* (aucun export brut tiers `allow_raw_audio_export = False`, aucune réutilisation IA externe).

---

## 3. Contenus exclus de la collecte et de la publication

Doivent être systématiquement refusés (`cultural_validation_status = 'rejected'`) :
- Formules initiatiques, liturgiques ésotériques ou savoirs coutumiers réservés non destinés à un public ouvert ;
- Généalogies privées litigieuses ou récits nominatifs portant atteinte à l’honneur ou à la vie privée de personnes ou de familles ;
- Propos hiérarchisant ou dénigrant des groupes statutaires, des régions ou d’autres variétés linguistiques peules ;
- Tout enregistrement impliquant un mineur sans autorisation écrite vérifiée du représentant légal.

---

## 4. Machine à 7 statuts et matrice des rôles (Double Veto)

```
draft ──► in_review ──► native_reviewed ──► committee_validated ──► approved_for_publication ──► published
  ▲            │               │                     │                                               │
  └────────────┴───────────────┴─────────────────────┴───────── (rejet / correction)                 ▼
                                                                                         archived_or_withdrawn
```

| Étape / Garantie | Qui signe dans `pdl_gov_validation_review` ? | Règle bloquante dans le code (`models.py`) |
|---|---|---|
| **Relecture native (`native_reviewed`)** | Locuteur natif habilité pour le `variety_code` (`role = native_reviewer`). | Obligatoire sur la version SemVer exacte (`semver_reviewed = semver`). |
| **Validation scientifique (`committee_validated`)** | Linguiste référent de la variété (`role = linguist`), **personne distincte** du relecteur natif. | Vérifie l’orthographe, les classes, les mutations et la provenance ; bloque si même personne que `native_reviewed`. |
| **Validation culturelle (`elder_validated`)** | Ancien / spécialiste de tradition orale (`role = elder_cultural_reviewer`). | **Veto absolu** obligatoire sur tout `PdlCulturalNode` avant `approved_for_publication` ou `published`. |
| **Droit de retrait (`revoke()`)** | Déclenché sur demande du contributeur ou des ayants droit légitimes (délai contractuel maximal : **30 jours**, exécution technique immédiate). | `PdlFpicConsent.revoke()` passe instantanément tous les audios liés en `archived_or_withdrawn` et insère un `PdlWithdrawalTombstone` incrémental pour purger les caches hors ligne des téléphones lors de la synchronisation suivante. |
