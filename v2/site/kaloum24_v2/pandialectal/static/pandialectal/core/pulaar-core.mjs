/**
 * @pulaar/core — Moteur client Offline-First (PWA Web & React Native Expo).
 *
 * Miroir déterministe exact de `kaloum24_v2.pandialectal.core` (Python 3.13) :
 * 1. Normalisation Unicode NFC & évaluation orthographique Pulaar à 4 niveaux
 * 2. Planificateur FSRS v5 multi-variétés & rejeu d'événements hors ligne
 * 3. Automate adaptatif (cold-start N>=15, fatigue +40%, test d'accélération, anti-frustration)
 *
 * Zéro dépendance externe, zéro appel réseau.
 */

export const ALGORITHM_VERSION = "fsrs5-pulaar-1.0.0";
export const HOOKED_LETTERS = Object.freeze(["ɓ", "ɗ", "ŋ", "ñ", "ƴ", "Ɓ", "Ɗ", "Ŋ", "Ñ", "Ƴ"]);

const FSRS_FACTOR = 19.0 / 81.0;
const FSRS_DECAY = -0.5;
const MIN_STABILITY_DAYS = 0.1;
const MAX_STABILITY_DAYS = 3650.0;
const DEFAULT_INITIAL_STABILITY = 1.0;
const DEFAULT_INITIAL_DIFFICULTY = 5.0;

const APOSTROPHE_RE = /[’‘ʼ`ˈ´]/g;
const HOOK_FOLD_MAP = { "ɓ": "b", "ɗ": "d", "ƴ": "y", "ŋ": "ng", "ñ": "ny" };

function clamp(val, low, high) {
  return Math.max(low, Math.min(high, val));
}

function round6(val) {
  return Math.round(val * 1e6) / 1e6;
}

export function normaliserPulaar(texte) {
  if (!texte) return "";
  return String(texte)
    .normalize("NFC")
    .replace(APOSTROPHE_RE, "'")
    .replace(/\s+/g, " ")
    .trim();
}

function formeComparable(texte) {
  return normaliserPulaar(texte).replace(/[.!?…]+$/, "").trim().toLowerCase();
}

function replierCrochets(texteCmp) {
  return texteCmp.replace(/[ɓɗƴŋñ]/g, (ch) => HOOK_FOLD_MAP[ch] || ch);
}

export function cleRechercheTolerante(texte) {
  const base = replierCrochets(formeComparable(texte || ""));
  const sansDiacritiques = base.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  return sansDiacritiques
    .replace(/'/g, "")
    .replace(/[^a-z0-9 ]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function evaluerSaisiePulaar(
  saisie,
  attendu,
  variantes = [],
  ciblePhonologique = null,
  numeroEssai = 1
) {
  const saisieNorm = normaliserPulaar(saisie);
  const attenduNorm = normaliserPulaar(attendu);
  const sCmp = formeComparable(saisieNorm);
  const aCmp = formeComparable(attenduNorm);

  if (!sCmp) {
    return {
      outcome: "LINGUISTIC_ERROR",
      is_accepted: false,
      score: 0.0,
      normalized_input: saisieNorm,
      expected_canonical: attenduNorm,
      error_category: "lexical_confusion",
      variant_kind: null,
      guidance: "Saisie vide.",
    };
  }

  if (sCmp === aCmp) {
    return {
      outcome: "EXACT",
      is_accepted: true,
      score: 1.0,
      normalized_input: saisieNorm,
      expected_canonical: attenduNorm,
      error_category: null,
      variant_kind: null,
      guidance: "",
    };
  }

  for (const v of variantes || []) {
    const vCmp = formeComparable(v.form || "");
    if (vCmp && sCmp === vCmp) {
      const acceptee = v.accept_without_penalty !== undefined ? Boolean(v.accept_without_penalty) : true;
      const note = v.guidance || `Variante reconnue ; la graphie canonique ici est « ${attenduNorm} ».`;
      if (acceptee) {
        return {
          outcome: "ORTHO_VARIANT",
          is_accepted: true,
          score: 1.0,
          normalized_input: saisieNorm,
          expected_canonical: attenduNorm,
          error_category: null,
          variant_kind: v.kind || "documented_variant",
          guidance: note,
        };
      }
      return {
        outcome: numeroEssai === 1 && ciblePhonologique !== "dialect_contrast" ? "NEAR_MISS" : "LINGUISTIC_ERROR",
        is_accepted: false,
        score: 0.0,
        normalized_input: saisieNorm,
        expected_canonical: attenduNorm,
        error_category: "lexical_confusion",
        variant_kind: v.kind || "cross_dialect_cognate",
        guidance: note,
      };
    }
  }

  if (replierCrochets(sCmp) === replierCrochets(aCmp)) {
    const near = numeroEssai === 1 && ciblePhonologique !== "hooked_consonant";
    return {
      outcome: near ? "NEAR_MISS" : "LINGUISTIC_ERROR",
      is_accepted: false,
      score: 0.0,
      normalized_input: saisieNorm,
      expected_canonical: attenduNorm,
      error_category: "hooked_consonant",
      variant_kind: null,
      guidance: near
        ? "Presque ! Vérifie les consonnes spécifiques du Pulaar (ɓ, ɗ, ŋ, ñ, ƴ)."
        : `Attention à la distinction des consonnes à crochet : « ${attenduNorm} ».`,
    };
  }

  if (sCmp.replace(/([aeiou])\1+/gi, "$1") === aCmp.replace(/([aeiou])\1+/gi, "$1")) {
    const near = numeroEssai === 1 && ciblePhonologique !== "vowel_length";
    return {
      outcome: near ? "NEAR_MISS" : "LINGUISTIC_ERROR",
      is_accepted: false,
      score: 0.0,
      normalized_input: saisieNorm,
      expected_canonical: attenduNorm,
      error_category: "vowel_length",
      variant_kind: null,
      guidance: near
        ? "Presque ! Vérifie la longueur des voyelles (brève vs double : aa, ee, ii, oo, uu)."
        : `En Pulaar, la longueur vocalique change le sens : « ${attenduNorm} ».`,
    };
  }

  if (
    sCmp.replace(/([bcdfghjklmnpqrstvwxyzɓɗŋñƴ])\1+/gi, "$1") ===
    aCmp.replace(/([bcdfghjklmnpqrstvwxyzɓɗŋñƴ])\1+/gi, "$1")
  ) {
    const near = numeroEssai === 1 && ciblePhonologique !== "gemination";
    return {
      outcome: near ? "NEAR_MISS" : "LINGUISTIC_ERROR",
      is_accepted: false,
      score: 0.0,
      normalized_input: saisieNorm,
      expected_canonical: attenduNorm,
      error_category: "gemination",
      variant_kind: null,
      guidance: near
        ? "Presque ! Vérifie la consonne géminée (doublée)."
        : `Attention à la gémination consonantique : « ${attenduNorm} ».`,
    };
  }

  const sTokens = sCmp.split(" ");
  const aTokens = aCmp.split(" ");
  let errorCat = "lexical_confusion";
  if (sTokens.length === aTokens.length && aTokens.length >= 2) {
    if (sTokens[0] === aTokens[0] && sTokens.slice(1).join(" ") !== aTokens.slice(1).join(" ")) {
      errorCat = "noun_class_agreement";
    } else if (
      sTokens.slice(1).join(" ") === aTokens.slice(1).join(" ") &&
      sTokens[0].slice(0, 2) !== aTokens[0].slice(0, 2)
    ) {
      errorCat = "initial_mutation";
    }
  }

  return {
    outcome: "LINGUISTIC_ERROR",
    is_accepted: false,
    score: 0.0,
    normalized_input: saisieNorm,
    expected_canonical: attenduNorm,
    error_category: errorCat,
    variant_kind: null,
    guidance: `Forme attendue : « ${attenduNorm} ».`,
  };
}

// ============================================================================
// FSRS v5 Multi-Variétés
// ============================================================================

export function retrievability(elapsedDays, stabilityDays) {
  const s = Math.max(MIN_STABILITY_DAYS, Number(stabilityDays));
  const dt = Math.max(0.0, Number(elapsedDays));
  return Math.pow(1.0 + FSRS_FACTOR * (dt / s), FSRS_DECAY);
}

export function nextIntervalDays(stabilityDays, targetRetrievability = 0.9) {
  const s = Math.max(MIN_STABILITY_DAYS, Number(stabilityDays));
  const r = clamp(Number(targetRetrievability), 0.7, 0.99);
  if (Math.abs(r - 0.9) < 1e-9) return s;
  return s * ((Math.pow(r, 1.0 / FSRS_DECAY) - 1.0) / FSRS_FACTOR);
}

export function createFsrsCard(overrides = {}) {
  return {
    stability_days: DEFAULT_INITIAL_STABILITY,
    difficulty: DEFAULT_INITIAL_DIFFICULTY,
    last_review_utc: null,
    reps: 0,
    lapses: 0,
    consecutive_fails: 0,
    penalized_in_session_id: null,
    ...overrides,
  };
}

export function initializeCardWithTransfer(
  refStabilityDays,
  relationType = null,
  tauIdentical = 0.35,
  tauRegularShift = 0.15,
  maxInitialStabilityDays = 7.0
) {
  let s0 = DEFAULT_INITIAL_STABILITY;
  let d0 = DEFAULT_INITIAL_DIFFICULTY;
  if (refStabilityDays !== null && refStabilityDays !== undefined && refStabilityDays >= 21.0 && relationType) {
    const rel = String(relationType).toUpperCase();
    if (rel === "IDENTICAL") {
      const bonus = 1.0 + tauIdentical * Math.log(1.0 + refStabilityDays);
      s0 = Math.min(maxInitialStabilityDays, s0 * bonus);
    } else if (rel === "REGULAR_SHIFT") {
      const bonus = 1.0 + tauRegularShift * Math.log(1.0 + refStabilityDays);
      s0 = Math.min(3.5, s0 * bonus);
      d0 = clamp(d0 + 1.0, 1.0, 10.0);
    } else if (rel === "STRUCTURAL_DIVERGENCE" || rel === "LEXICAL_DIVERGENCE") {
      s0 = DEFAULT_INITIAL_STABILITY;
      d0 = clamp(d0 + 1.5, 1.0, 10.0);
    }
  }
  return createFsrsCard({ stability_days: round6(s0), difficulty: round6(d0) });
}

function updateDifficulty(currentD, grade) {
  const delta = -0.85 * (grade - 3.0);
  const reverted = 0.9 * (currentD + delta) + 0.1 * DEFAULT_INITIAL_DIFFICULTY;
  return clamp(reverted, 1.0, 10.0);
}

export function reviewCard(card, grade, isFreeRecall, occurredAtUtc, sessionId = null) {
  if (![1, 2, 3, 4].includes(grade)) {
    throw new Error(`Grade FSRS invalide : ${grade}`);
  }
  let elapsedDays = 0.0;
  if (card.last_review_utc !== null && card.last_review_utc !== undefined) {
    elapsedDays = Math.max(0.0, (occurredAtUtc - card.last_review_utc) / 86400.0);
  }
  const rNow =
    card.last_review_utc === null || card.last_review_utc === undefined
      ? 1.0
      : retrievability(elapsedDays, card.stability_days);
  const newD = updateDifficulty(card.difficulty, grade);

  if (grade === 1) {
    card.consecutive_fails += 1;
    if (sessionId && card.penalized_in_session_id === sessionId) {
      card.last_review_utc = occurredAtUtc;
      return card;
    }
    card.lapses += 1;
    const newS = 0.3 * Math.pow(newD, -0.25) * Math.pow(card.stability_days, 0.7);
    card.stability_days = round6(clamp(newS, 0.2, Math.max(0.2, card.stability_days)));
    card.difficulty = round6(newD);
    card.last_review_utc = occurredAtUtc;
    card.penalized_in_session_id = sessionId;
    return card;
  }

  card.consecutive_fails = 0;
  card.reps += 1;
  const modalityWeight = isFreeRecall ? 1.0 : 0.55;
  const gradeFactor = grade === 2 ? 0.45 : grade === 4 ? 1.3 : 1.0;

  let newS;
  if (card.last_review_utc === null || card.last_review_utc === undefined) {
    const firstMult = { 2: 0.85, 3: 1.6, 4: 2.6 }[grade];
    const effectiveMult = 1.0 + (firstMult - 1.0) * modalityWeight;
    newS = Math.max(card.stability_days, card.stability_days * effectiveMult);
  } else {
    const gain =
      modalityWeight *
      gradeFactor *
      Math.exp(0.95) *
      (11.0 - newD) *
      Math.pow(card.stability_days, -0.2) *
      (Math.exp(0.8 * (1.0 - rNow)) - 1.0);
    newS = card.stability_days * (1.0 + Math.max(0.05 * modalityWeight, gain));
  }

  card.stability_days = round6(clamp(newS, MIN_STABILITY_DAYS, MAX_STABILITY_DAYS));
  card.difficulty = round6(newD);
  card.last_review_utc = occurredAtUtc;
  return card;
}

export function replayReviewEvents(events, initialCard = null) {
  const dedup = new Map();
  for (const ev of events) {
    if (!dedup.has(ev.event_id)) dedup.set(ev.event_id, ev);
  }
  const ordered = Array.from(dedup.values()).sort((a, b) => {
    if (a.occurred_at_utc !== b.occurred_at_utc) return a.occurred_at_utc - b.occurred_at_utc;
    return a.event_id < b.event_id ? -1 : a.event_id > b.event_id ? 1 : 0;
  });
  const card = createFsrsCard({
    stability_days: initialCard ? initialCard.stability_days : DEFAULT_INITIAL_STABILITY,
    difficulty: initialCard ? initialCard.difficulty : DEFAULT_INITIAL_DIFFICULTY,
  });
  for (const ev of ordered) {
    if (ev.invalidated_by_erratum && ev.fsrs_grade === 1) continue;
    reviewCard(card, ev.fsrs_grade, Boolean(ev.is_free_recall), ev.occurred_at_utc, ev.session_id || null);
  }
  return card;
}

// ============================================================================
// Automate Adaptatif (Cold-Start, Fatigue, Accélération)
// ============================================================================

export const DEFAULT_ENGINE_CONFIG = Object.freeze({
  cold_start_min_samples: 15,
  outlier_max_latency_ms: 45000,
  target_retrievability: 0.9,
  accel_min_accuracy: 0.9,
  accel_min_sessions: 3,
  accel_min_session_gap_hours: 4.0,
  accel_max_latency_ratio: 1.0,
  accel_test_pass_score: 0.85,
  fatigue_window_size: 6,
  fatigue_latency_ratio: 1.4,
  concept_consecutive_fails: 3,
  format_max_abandons_in_session: 2,
  long_session_minutes: 22.0,
  long_session_min_accuracy: 0.65,
  recovery_consecutive_successes: 3,
  challenge_window_size: 20,
  challenge_unlock_accuracy: 0.85,
  challenge_exit_consecutive_fails: 2,
});

export function median(values) {
  if (!values || values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2.0;
}

export function computePerformance(attempt, cfg = DEFAULT_ENGINE_CONFIG) {
  const netMs = Math.max(250, Math.trunc(attempt.total_ms) - Math.trunc(attempt.audio_play_ms || 0));
  const isOutlier = netMs > cfg.outlier_max_latency_ms || attempt.outcome === "ABANDONED";
  let pedagogicalScore = 0.0;
  let fsrsGrade = 1;
  if (attempt.outcome === "EXACT" || attempt.outcome === "ORTHO_VARIANT") {
    pedagogicalScore = 1.0;
    fsrsGrade = attempt.is_free_recall && attempt.attempt_number === 1 ? 4 : 3;
  } else if (attempt.outcome === "NEAR_MISS_RETRY_OK") {
    pedagogicalScore = 0.75;
    fsrsGrade = 2;
  }
  return {
    pedagogical_score: pedagogicalScore,
    fsrs_grade: fsrsGrade,
    net_ms: netMs,
    is_outlier: isOutlier,
    is_correct: pedagogicalScore >= 0.75,
  };
}

export function hasSufficientLatencyData(latencyHistoryByType, exerciseType, cfg = DEFAULT_ENGINE_CONFIG) {
  const arr = latencyHistoryByType[exerciseType] || [];
  return arr.length >= cfg.cold_start_min_samples;
}
