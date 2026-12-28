/**
 * Contrôleur client Pulaar Pandialectal (Lot 2).
 * - Charge dynamiquement `pulaar-core.mjs` via `data-core-url` (compatible ManifestStaticFilesStorage).
 * - Gère la mémoire FSRS v5 locale, la file de synchronisation hors-ligne et le téléchargement du pack.
 * - Anime le ruban clavier Pulaar (ɓ, ɗ, ŋ, ñ, ƴ), l'évaluateur NFC 4 niveaux et la détection de fatigue.
 */

const STORAGE_UUID = "pdl_pseudo_learner_uuid_v1";
const STORAGE_CARDS = "pdl_fsrs_cards_v1";
const STORAGE_QUEUE = "pdl_sync_queue_v1";
const STORAGE_CURRICULUM = "pdl_offline_curriculum_v1";
const STORAGE_PACKS = "pdl_offline_packs_v2";
const STORAGE_TOMBSTONE_SEQ = "pdl_tombstone_seq_v1";
const CACHE_NAME = "pandialectal-offline-v2";

async function registerPwaServiceWorker(swUrl) {
  if (!swUrl || !("serviceWorker" in navigator)) return null;
  try {
    return await navigator.serviceWorker.register(swUrl, { scope: "/pulaar/pandialectal/" });
  } catch {
    return null;
  }
}

async function applyWithdrawalTombstones(manifestUrl) {
  if (!navigator.onLine || !manifestUrl) return;
  const sinceSeq = Number(localStorage.getItem(STORAGE_TOMBSTONE_SEQ) || "0") || 0;
  try {
    const resp = await fetch(`${manifestUrl}?since_tombstone_seq=${sinceSeq}`);
    if (!resp.ok) return;
    const data = await resp.json();
    const stones = data.withdrawal_tombstones || [];
    if (!stones.length) return;
    const maxSeq = Math.max(sinceSeq, ...stones.map((t) => Number(t.server_seq) || 0));
    localStorage.setItem(STORAGE_TOMBSTONE_SEQ, String(maxSeq));
    // Purger le cache hors-ligne si un audio a été retiré (FPIC révoqué)
    if (stones.some((t) => t.target_type === "audio_recording") && "caches" in window) {
      await caches.delete(CACHE_NAME);
      localStorage.removeItem(STORAGE_PACKS);
    }
  } catch {
    // Hors-ligne ou erreur réseau : on réessaiera à la prochaine connexion
  }
}

function getOrCreateLearnerUuid() {
  let id = localStorage.getItem(STORAGE_UUID);
  if (!id) {
    id = (crypto && crypto.randomUUID)
      ? crypto.randomUUID()
      : "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
          const r = (Math.random() * 16) | 0;
          return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
        });
    localStorage.setItem(STORAGE_UUID, id);
  }
  return id;
}

function loadJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function saveJson(key, val) {
  try {
    localStorage.setItem(key, JSON.stringify(val));
  } catch {
    // Quota localStorage plein — on continue sans bloquer l'apprenant
  }
}

async function flushSyncQueue(syncPushUrl) {
  if (!navigator.onLine || !syncPushUrl) return { synced: 0 };
  const queue = loadJson(STORAGE_QUEUE, []);
  if (!queue.length) return { synced: 0 };
  const batch = queue.slice(0, 50);
  try {
    const resp = await fetch(syncPushUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pseudo_learner_uuid: getOrCreateLearnerUuid(),
        events: batch,
      }),
    });
    if (!resp.ok) return { synced: 0 };
    const data = await resp.json();
    const ack = new Set(data.acknowledged_event_ids || []);
    const remaining = queue.filter((ev) => !ack.has(ev.event_id));
    saveJson(STORAGE_QUEUE, remaining);
    return { synced: ack.size, remaining: remaining.length };
  } catch {
    return { synced: 0 };
  }
}

function updateNetworkBanner() {
  const banner = document.getElementById("pdl-net-banner");
  if (!banner) return;
  const queue = loadJson(STORAGE_QUEUE, []);
  if (!navigator.onLine) {
    banner.hidden = false;
    banner.className = "pdl-banner pdl-banner--offline";
    banner.textContent = `Mode hors-ligne actif — votre progression est enregistrée sur cet appareil (${queue.length} événement(s) en attente de synchronisation).`;
  } else if (queue.length > 0) {
    banner.hidden = false;
    banner.className = "pdl-banner";
    banner.textContent = `Connexion rétablie — ${queue.length} événement(s) local(aux) prêt(s) à synchroniser.`;
  } else {
    banner.hidden = true;
  }
}

async function initDashboard(root, core) {
  const cards = loadJson(STORAGE_CARDS, {});
  const nowSec = Date.now() / 1000;
  let mastered = 0;
  let due = 0;
  for (const key of Object.keys(cards)) {
    const c = cards[key];
    const dtDays = c.last_review_utc ? Math.max(0, (nowSec - c.last_review_utc) / 86400) : 999;
    const r = core.retrievability(dtDays, c.stability_days || 1);
    if (r >= 0.8 && (c.stability_days || 0) >= 2.0) mastered += 1;
    if (r < 0.85) due += 1;
  }
  const elMastered = document.getElementById("pdl-stat-mastered");
  const elDue = document.getElementById("pdl-stat-due");
  const elOffline = document.getElementById("pdl-stat-offline");
  if (elMastered) elMastered.textContent = String(mastered);
  if (elDue) elDue.textContent = String(due);
  const cached = loadJson(STORAGE_CURRICULUM, null);
  const savedPacks = loadJson(STORAGE_PACKS, {});
  const packKeys = Object.keys(savedPacks);
  if (elOffline) {
    elOffline.textContent = packKeys.length ? `${packKeys.length} pack(s)` : (cached ? "Téléchargé" : "Non téléchargé");
  }

  const dlMsg = document.getElementById("pdl-offline-status");
  const progWrap = document.getElementById("pdl-offline-progress-wrap");
  const progBar = document.getElementById("pdl-offline-progress-bar");
  const packBtns = document.querySelectorAll("[data-pdl-pack-level]");

  async function downloadPack(levelCode) {
    const baseUrl = root.dataset.curriculumUrl;
    const url = levelCode && levelCode !== "ALL" ? `${baseUrl}?level=${encodeURIComponent(levelCode)}` : baseUrl;
    packBtns.forEach((b) => { b.disabled = true; });
    if (progWrap) progWrap.hidden = false;
    if (progBar) progBar.style.width = "15%";
    if (dlMsg) dlMsg.textContent = `Téléchargement du pack ${levelCode} en cours…`;
    try {
      const resp = await fetch(url);
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const data = await resp.json();
      if (levelCode === "ALL") saveJson(STORAGE_CURRICULUM, data);
      const urlsToCache = [
        url,
        window.location.pathname,
        root.dataset.coreUrl,
        root.dataset.comparerUrl,
        root.dataset.cultureUrl,
        ...(data.lesson_urls || []),
        ...(data.audio_urls || []),
      ].filter(Boolean);

      if ("caches" in window) {
        const cache = await caches.open(CACHE_NAME);
        let done = 0;
        for (const u of urlsToCache) {
          try { await cache.add(u); } catch { /* ignore individual asset failure */ }
          done += 1;
          if (progBar) progBar.style.width = `${Math.min(100, Math.round(20 + (done / Math.max(1, urlsToCache.length)) * 80))}%`;
        }
      } else if (progBar) {
        progBar.style.width = "100%";
      }

      const packs = loadJson(STORAGE_PACKS, {});
      packs[levelCode] = { kb: data.estimated_kb || 1, lessons: (data.lesson_urls || []).length, at: new Date().toISOString() };
      saveJson(STORAGE_PACKS, packs);
      if (elOffline) elOffline.textContent = `${Object.keys(packs).length} pack(s)`;
      if (dlMsg) {
        dlMsg.textContent = `Pack ${levelCode} prêt hors-ligne (~${data.estimated_kb || 1} Ko, ${(data.lesson_urls || []).length} leçons, ${(data.comparisons || []).length} capsules).`;
      }
    } catch {
      if (dlMsg) dlMsg.textContent = "Impossible de télécharger hors connexion. Réessayez avec une connexion active.";
    } finally {
      packBtns.forEach((b) => { b.disabled = false; });
    }
  }

  packBtns.forEach((btn) => {
    btn.addEventListener("click", () => downloadPack(btn.dataset.pdlPackLevel || "ALL"));
  });

  const clearBtn = document.getElementById("pdl-offline-clear");
  if (clearBtn) {
    clearBtn.addEventListener("click", async () => {
      if ("caches" in window) await caches.delete(CACHE_NAME);
      localStorage.removeItem(STORAGE_PACKS);
      localStorage.removeItem(STORAGE_CURRICULUM);
      if (elOffline) elOffline.textContent = "Non téléchargé";
      if (progWrap) progWrap.hidden = true;
      if (dlMsg) dlMsg.textContent = "Cache hors-ligne vidé (votre progression FSRS locale est conservée).";
    });
  }

  await applyWithdrawalTombstones(root.dataset.manifestUrl);
  await flushSyncQueue(root.dataset.syncPushUrl);
  updateNetworkBanner();
}

function initGrammarTabs() {
  const tabs = document.querySelectorAll("[data-pdl-tab]");
  tabs.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.pdlTab;
      tabs.forEach((b) => b.setAttribute("aria-selected", String(b === btn)));
      document.querySelectorAll("[data-pdl-panel]").forEach((p) => {
        p.hidden = p.dataset.pdlPanel !== target;
      });
    });
  });
}

function initLessonRunner(root, core) {
  const dataEl = document.getElementById("pdl-exercises-data");
  if (!dataEl) return;
  const exercises = JSON.parse(dataEl.textContent || "[]");
  if (!exercises.length) return;

  const box = document.getElementById("pdl-runner");
  const bar = document.getElementById("pdl-progress-bar");
  const counter = document.getElementById("pdl-counter");
  const fatigueBox = document.getElementById("pdl-fatigue-alert");
  const sessionId = "sess-" + Date.now();

  let index = 0;
  let attemptNumber = 1;
  let consecutiveErrors = 0;
  let correctCount = 0;
  let startMs = performance.now();
  let selectedChoice = "";

  function recordFsrs(ex, grade, durationMs) {
    const cards = loadJson(STORAGE_CARDS, {});
    const key = `${ex.concept_code}::fuc`;
    const prev = cards[key] || core.createFsrsCard();
    const nowSec = Date.now() / 1000;
    const isFreeRecall = ex.modality === "free_written_recall";
    const next = core.reviewCard(prev, grade, isFreeRecall, nowSec, sessionId);
    cards[key] = next;
    saveJson(STORAGE_CARDS, cards);

    const queue = loadJson(STORAGE_QUEUE, []);
    queue.push({
      event_id: (crypto && crypto.randomUUID) ? crypto.randomUUID() : `ev-${Date.now()}-${Math.random()}`,
      concept_code: ex.concept_code,
      variety_code: "fuc",
      content_semver: "1.0.0",
      session_id: sessionId,
      fsrs_grade: grade,
      is_free_recall: isFreeRecall,
      duration_net_ms: Math.round(durationMs),
      occurred_at_utc: new Date().toISOString(),
    });
    saveJson(STORAGE_QUEUE, queue);
    flushSyncQueue(root.dataset.syncPushUrl).then(updateNetworkBanner);
  }

  function render() {
    if (index >= exercises.length) {
      if (bar) bar.style.width = "100%";
      if (counter) counter.textContent = `Terminé (${exercises.length}/${exercises.length})`;
      const nextUrl = root.dataset.nextLessonUrl;
      const dashUrl = root.dataset.dashboardUrl;
      box.innerHTML = `
        <h3>Leçon terminée !</h3>
        <p>Score de cette session : <strong>${correctCount} / ${exercises.length}</strong>. Votre mémoire FSRS a été mise à jour localement${navigator.onLine ? " et synchronisée" : " (synchronisation automatique au retour du réseau"}.</p>
        <div style="display:flex;gap:.75rem;flex-wrap:wrap;margin-top:1rem;">
          ${nextUrl ? `<a class="pdl-btn" href="${nextUrl}">Leçon suivante →</a>` : ""}
          <a class="pdl-btn pdl-btn--secondary" href="${dashUrl}">Retour au tableau de bord</a>
        </div>
      `;
      return;
    }

    const ex = exercises[index];
    attemptNumber = 1;
    selectedChoice = "";
    startMs = performance.now();
    if (bar) bar.style.width = `${Math.round((index / exercises.length) * 100)}%`;
    if (counter) counter.textContent = `Exercice ${index + 1} / ${exercises.length}`;

    const isFree = ex.modality === "free_written_recall";
    const specialChars = ["ɓ", "ɗ", "ŋ", "ñ", "ƴ", "Ɓ", "Ɗ", "Ŋ", "Ñ", "Ƴ", "'"];

    box.innerHTML = `
      <p class="pdl-meta">Concept : <strong>${ex.concept_title}</strong> · Source : ${ex.source_code} (${ex.source_locator})</p>
      <p style="font-size:1.05rem;font-weight:600;margin:.5rem 0 1rem;">${ex.prompt_fr}</p>
      ${ex.audio_url ? `
        <div style="margin:0 0 1rem;display:flex;align-items:center;gap:.6rem;flex-wrap:wrap;">
          <audio id="pdl-ex-audio" controls preload="none" src="${ex.audio_url}"></audio>
          <button type="button" class="pdl-btn pdl-btn--secondary" onclick="const a=document.getElementById('pdl-ex-audio');if(a){a.currentTime=0;a.play();}">Réécouter</button>
        </div>
      ` : ""}
      ${isFree ? `
        <label for="pdl-answer-input" class="pdl-meta">Votre réponse en Pulaar (Unicode NFC) :</label>
        <input id="pdl-answer-input" class="pdl-input" type="text" lang="ff" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="${ex.hint || "Tapez ici ou utilisez les lettres spéciales ci-dessous"}">
        <div class="pdl-kbd" role="group" aria-label="Ruban clavier spécial Pulaar">
          ${specialChars.map((ch) => `<button type="button" data-pdl-char="${ch}" aria-label="Insérer ${ch}">${ch}</button>`).join("")}
        </div>
      ` : `
        <div class="pdl-choices" role="radiogroup">
          ${(ex.choices || []).map((ch) => `<button type="button" class="pdl-choice" data-pdl-choice="${ch.replace(/"/g, "&quot;")}">${ch}</button>`).join("")}
        </div>
      `}
      <div style="display:flex;gap:.75rem;flex-wrap:wrap;align-items:center;">
        <button type="button" id="pdl-check-btn" class="pdl-btn">Vérifier</button>
        <button type="button" id="pdl-next-btn" class="pdl-btn pdl-btn--secondary" hidden>Suivant →</button>
      </div>
      <div id="pdl-feedback" class="pdl-feedback" hidden aria-live="polite"></div>
    `;

    const inputEl = document.getElementById("pdl-answer-input");
    if (inputEl) {
      inputEl.focus();
      box.querySelectorAll("[data-pdl-char]").forEach((btn) => {
        btn.addEventListener("mousedown", (e) => e.preventDefault());
        btn.addEventListener("click", () => {
          const ch = btn.dataset.pdlChar;
          const start = inputEl.selectionStart ?? inputEl.value.length;
          const end = inputEl.selectionEnd ?? inputEl.value.length;
          inputEl.value = inputEl.value.slice(0, start) + ch + inputEl.value.slice(end);
          inputEl.setSelectionRange(start + ch.length, start + ch.length);
          inputEl.focus();
        });
      });
      inputEl.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          const nextBtn = document.getElementById("pdl-next-btn");
          if (nextBtn && !nextBtn.hidden) nextBtn.click();
          else document.getElementById("pdl-check-btn")?.click();
        }
      });
    }

    box.querySelectorAll("[data-pdl-choice]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedChoice = btn.dataset.pdlChoice;
        box.querySelectorAll("[data-pdl-choice]").forEach((b) => b.classList.remove("is-selected"));
        btn.classList.add("is-selected");
      });
    });

    const checkBtn = document.getElementById("pdl-check-btn");
    const nextBtn = document.getElementById("pdl-next-btn");
    const fb = document.getElementById("pdl-feedback");

    checkBtn.addEventListener("click", () => {
      const answer = isFree ? (inputEl ? inputEl.value.trim() : "") : selectedChoice;
      if (!answer) {
        fb.hidden = false;
        fb.className = "pdl-feedback pdl-feedback--warn";
        fb.textContent = "Choisissez ou saisissez une réponse avant de vérifier.";
        return;
      }

      const formattedVariants = (ex.variants || []).map((v) =>
        typeof v === "string"
          ? { form: v, kind: "subregional_variant", accept_without_penalty: true, guidance: "Variante acceptée." }
          : v
      );
      const diag = core.evaluerSaisiePulaar(
        answer,
        ex.expected_canonical,
        formattedVariants,
        ex.phonological_focus || null,
        attemptNumber
      );
      const durationMs = performance.now() - startMs;
      fb.hidden = false;

      if (diag.outcome === "EXACT" || diag.outcome === "ORTHO_VARIANT") {
        correctCount += 1;
        consecutiveErrors = 0;
        if (fatigueBox) fatigueBox.hidden = true;
        fb.className = "pdl-feedback pdl-feedback--ok";
        fb.innerHTML = `<strong>${diag.outcome === "EXACT" ? "Exact !" : "Accepté (variante orthographique)"}</strong>${diag.guidance ? ` — ${diag.guidance}` : ""}<br><span>${ex.explanation_fr}</span>`;
        checkBtn.hidden = true;
        nextBtn.hidden = false;
        recordFsrs(ex, attemptNumber === 1 ? 3 : 2, durationMs);
      } else if (diag.outcome === "NEAR_MISS" && attemptNumber === 1) {
        attemptNumber += 1;
        fb.className = "pdl-feedback pdl-feedback--warn";
        fb.innerHTML = `<strong>Presque ! (essai libre sans pénalité)</strong>${diag.guidance ? ` — ${diag.guidance}` : ""}`;
      } else {
        consecutiveErrors += 1;
        fb.className = "pdl-feedback pdl-feedback--err";
        fb.innerHTML = `<strong>Réponse attendue : <span lang="ff">${ex.expected_canonical}</span></strong><br>${ex.explanation_fr}`;
        checkBtn.hidden = true;
        nextBtn.hidden = false;
        recordFsrs(ex, 1, durationMs);
        if (consecutiveErrors >= 3 && fatigueBox) {
          fatigueBox.hidden = false;
        }
      }
    });

    nextBtn.addEventListener("click", () => {
      index += 1;
      render();
    });
  }

  render();
}

function initCultureGates(core) {
  const dataEl = document.getElementById("pdl-culture-data");
  if (!dataEl) return;
  const nodes = JSON.parse(dataEl.textContent || "[]");
  const cards = loadJson(STORAGE_CARDS, {});
  const nowSec = Date.now() / 1000;

  nodes.forEach((node) => {
    const el = document.querySelector(`[data-culture-slug="${node.slug}"]`);
    if (!el) return;
    const reqs = node.required_concepts || [];
    let ok = true;
    for (const code of reqs) {
      const c = cards[`${code}::fuc`];
      if (!c || !c.last_review_utc) {
        ok = false;
        break;
      }
      const dtDays = Math.max(0, (nowSec - c.last_review_utc) / 86400);
      const r = core.retrievability(dtDays, c.stability_days || 0);
      if (r < node.min_r || (c.stability_days || 0) < node.min_s) {
        ok = false;
        break;
      }
    }
    const statusEl = el.querySelector("[data-culture-status]");
    const bodyEl = el.querySelector("[data-culture-body]");
    if (ok) {
      el.classList.remove("pdl-card--locked");
      if (statusEl) {
        statusEl.className = "pdl-badge pdl-badge--ok";
        statusEl.textContent = "Débloqué par maîtrise FSRS";
      }
      if (bodyEl) bodyEl.hidden = false;
    }
  });
}

async function boot() {
  const root = document.getElementById("pdl-app-root");
  if (!root || !root.dataset.coreUrl) return;
  const core = await import(root.dataset.coreUrl);
  if (root.dataset.swUrl) {
    registerPwaServiceWorker(root.dataset.swUrl);
  }
  window.addEventListener("online", () => {
    flushSyncQueue(root.dataset.syncPushUrl).then(updateNetworkBanner);
  });
  window.addEventListener("offline", updateNetworkBanner);

  initGrammarTabs();
  const page = root.dataset.page;
  if (page === "dashboard") await initDashboard(root, core);
  if (page === "lesson") initLessonRunner(root, core);
  if (page === "culture") initCultureGates(core);
  updateNetworkBanner();
}

boot();
