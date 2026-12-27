export declare const ALGORITHM_VERSION: string;
export declare const HOOKED_LETTERS: readonly string[];

export interface OrthographicVariantInput {
  form: string;
  kind?: string;
  accept_without_penalty?: boolean;
  guidance?: string;
}

export interface OrthographyEvaluationResult {
  outcome: "EXACT" | "ORTHO_VARIANT" | "NEAR_MISS" | "LINGUISTIC_ERROR";
  is_accepted: boolean;
  score: number;
  normalized_input: string;
  expected_canonical: string;
  error_category:
    | null
    | "hooked_consonant"
    | "vowel_length"
    | "gemination"
    | "noun_class_agreement"
    | "initial_mutation"
    | "lexical_confusion";
  variant_kind: string | null;
  guidance: string;
}

export interface FsrsCardState {
  stability_days: number;
  difficulty: number;
  last_review_utc: number | null;
  reps: number;
  lapses: number;
  consecutive_fails: number;
  penalized_in_session_id: string | null;
}

export interface ReviewEventRecord {
  event_id: string;
  occurred_at_utc: number;
  fsrs_grade: 1 | 2 | 3 | 4;
  is_free_recall: boolean;
  session_id?: string;
  invalidated_by_erratum?: boolean;
}

export declare function normaliserPulaar(texte: string | null | undefined): string;
export declare function cleRechercheTolerante(texte: string | null | undefined): string;
export declare function evaluerSaisiePulaar(
  saisie: string,
  attendu: string,
  variantes?: OrthographicVariantInput[],
  ciblePhonologique?: string | null,
  numeroEssai?: number
): OrthographyEvaluationResult;

export declare function retrievability(elapsedDays: number, stabilityDays: number): number;
export declare function nextIntervalDays(stabilityDays: number, targetRetrievability?: number): number;
export declare function createFsrsCard(overrides?: Partial<FsrsCardState>): FsrsCardState;
export declare function initializeCardWithTransfer(
  refStabilityDays: number | null,
  relationType?: string | null,
  tauIdentical?: number,
  tauRegularShift?: number,
  maxInitialStabilityDays?: number
): FsrsCardState;
export declare function reviewCard(
  card: FsrsCardState,
  grade: 1 | 2 | 3 | 4,
  isFreeRecall: boolean,
  occurredAtUtc: number,
  sessionId?: string | null
): FsrsCardState;
export declare function replayReviewEvents(
  events: ReviewEventRecord[],
  initialCard?: FsrsCardState | null
): FsrsCardState;
