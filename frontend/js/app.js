/**
 * Golf Intelligence — Mobile-First Apple iOS Controller
 * ---------------------------------------------------------------------------
 * - Hard 503 Service Unavailable Gate (hides entire UI if API/DB is down)
 * - Google Sign-In only (zero local password/SMTP forms)
 * - Scroll-snap Course Peek Carousel + 1-tap Course Quick Pills
 * - Swipeable Per-Hole Card with bottom AI Debrief CTA & collapsible scorecard
 * - Floating auto-dismiss toast pill (never shifts page layout)
 */

import {
  checkHealth,
  getAuthConfig,
  getAuthToken,
  clearAuthToken,
  setUnauthorizedHandler,
  setServiceDownHandler,
  loginWithGoogle,
  getCurrentUser,
  updateProfile,
  checkUsernameAvailability,
  getCourses,
  getCourseDetails,
  getRounds,
  getRoundDetails,
  createDraftRound,
  upsertHoleScore,
  deleteRound,
  analyzeRound,
  sendCoachMessage,
} from "./apiClient.js";

import {
  calculateLiveStats,
  renderHolePills,
  renderScorecardTable,
  renderSavedRoundsList,
  renderReadOnlyAnalysisSummary,
  renderDebriefAnalysis,
  renderChatMessages,
} from "./components.js";

const state = {
  activeView: "auth",
  user: null,
  courses: [],
  courseFilter: "",
  courseIndex: 0,
  roundsSort: "in_progress",
  activeCourseDetails: null,
  selectedTee: null,
  holeFormat: "18",
  activeRound: null,
  holes: [],
  savedHoles: new Set(),
  dirtyHoles: new Set(),
  activeHoleNumber: 1,
  activeAnalysis: null,
  debriefSlideIndex: 0,
  summaryOpen: false,
  chatByRoundId: {},
  googleRendered: false,
  toastTimer: null,
};

const el = {
  // 503 Gate & App Shell
  serviceDownScreen: document.getElementById("service-down-screen"),
  serviceErrorCode: document.getElementById("service-error-code"),
  serviceErrorMessage: document.getElementById("service-error-message"),
  btnRetryService: document.getElementById("btn-retry-service"),
  appShell: document.getElementById("app-shell"),
  toastPill: document.getElementById("toast-pill"),

  // Navigation
  btnBrandHome: document.getElementById("btn-brand-home"),
  desktopNav: document.getElementById("desktop-nav"),
  mobileTabbar: document.getElementById("mobile-tabbar"),
  navButtons: document.querySelectorAll("[data-view]"),
  views: document.querySelectorAll(".view-section"),
  stageStepper: document.getElementById("stage-stepper"),
  stageSteps: document.querySelectorAll(".stage-step"),
  userChip: document.getElementById("user-chip"),
  userAvatar: document.getElementById("user-avatar"),
  userDisplayName: document.getElementById("user-display-name"),
  btnLogout: document.getElementById("btn-logout"),

  // Profile View
  profileAvatar: document.getElementById("profile-avatar"),
  profileFullNameDisplay: document.getElementById("profile-full-name-display"),
  profileEmailDisplay: document.getElementById("profile-email-display"),
  profileMetaDisplay: document.getElementById("profile-meta-display"),
  profStatRounds: document.getElementById("prof-stat-rounds"),
  profStatBest: document.getElementById("prof-stat-best"),
  profStatAvg: document.getElementById("prof-stat-avg"),
  profStatBirdies: document.getElementById("prof-stat-birdies"),
  profileDetailsCard: document.getElementById("profile-details-card"),
  btnEditProfile: document.getElementById("btn-edit-profile"),
  btnCancelEditProfile: document.getElementById("btn-cancel-edit-profile"),
  profViewUsername: document.getElementById("prof-view-username"),
  profViewHandicap: document.getElementById("prof-view-handicap"),
  profViewHomeCourse: document.getElementById("prof-view-home-course"),
  profViewHand: document.getElementById("prof-view-hand"),
  profViewPhone: document.getElementById("prof-view-phone"),
  profViewCity: document.getElementById("prof-view-city"),
  profViewBio: document.getElementById("prof-view-bio"),
  profileForm: document.getElementById("profile-form"),
  profFullname: document.getElementById("prof-fullname"),
  profUsername: document.getElementById("prof-username"),
  btnCheckUsername: document.getElementById("btn-check-username"),
  profUsernameStatus: document.getElementById("prof-username-status"),
  profHandicap: document.getElementById("prof-handicap"),
  profPhone: document.getElementById("prof-phone"),
  profCity: document.getElementById("prof-city"),
  profHandGroup: document.getElementById("prof-hand-group"),
  profHomeCoursePills: document.getElementById("prof-home-course-pills"),
  profBio: document.getElementById("prof-bio"),
  btnSaveProfile: document.getElementById("btn-save-profile"),

  // Google Auth
  googleBtnSlot: document.getElementById("google-signin-button"),
  googleFallbackBtn: document.getElementById("btn-google-fallback"),
  googleAuthHint: document.getElementById("google-auth-hint"),
  authErrorMsg: document.getElementById("auth-error-msg"),

  // Setup
  resumeRoundBanner: document.getElementById("resume-round-banner"),
  btnToggleCourseSearch: document.getElementById("btn-toggle-course-search"),
  courseSearchBar: document.getElementById("course-search-bar"),
  courseSearchInput: document.getElementById("course-search-input"),
  btnClearCourseSearch: document.getElementById("btn-clear-course-search"),
  courseCounter: document.getElementById("course-counter"),
  coursePrevBtn: document.getElementById("course-prev-btn"),
  courseNextBtn: document.getElementById("course-next-btn"),
  courseViewport: document.getElementById("course-deck-viewport"),
  courseQuickPills: document.getElementById("course-quick-pills"),
  setupForm: document.getElementById("round-setup-form"),
  teeCardsGrid: document.getElementById("tee-cards-grid"),
  selectedTeeSummary: document.getElementById("selected-tee-summary"),
  formatCardsGrid: document.getElementById("format-cards-grid"),
  playedAtInput: document.getElementById("played-at-input"),
  notesInput: document.getElementById("notes-input"),
  setupSummaryLine: document.getElementById("setup-summary-line"),
  btnCreateRound: document.getElementById("btn-create-round"),

  // Scorecard
  scorecardEmpty: document.getElementById("scorecard-empty"),
  btnEmptyNewRound: document.getElementById("btn-empty-new-round"),
  btnEmptySavedRounds: document.getElementById("btn-empty-saved-rounds"),
  scoringWorkspace: document.getElementById("scoring-workspace"),
  btnBackSetup: document.getElementById("btn-back-setup"),
  scorecardRoundTitle: document.getElementById("scorecard-round-title"),
  scorecardRoundSubtitle: document.getElementById("scorecard-round-subtitle"),
  holePillsStrip: document.getElementById("hole-pills-strip"),
  statTotalStrokes: document.getElementById("stat-total-strokes"),
  statTotalPar: document.getElementById("stat-total-par"),
  statScoreToPar: document.getElementById("stat-score-to-par"),
  statFairwayPct: document.getElementById("stat-fairway-pct"),
  statThreePuttRate: document.getElementById("stat-three-putt-rate"),
  holeEditorCard: document.getElementById("hole-editor-card"),
  holeEditorForm: document.getElementById("hole-editor-form"),
  editorHoleHeading: document.getElementById("editor-hole-heading"),
  editorSwipeHint: document.getElementById("editor-swipe-hint"),
  editorHoleMeta: document.getElementById("editor-hole-meta"),
  editorScoreChip: document.getElementById("editor-score-chip"),
  editorThreePuttFlag: document.getElementById("editor-three-putt-flag"),
  holeSaveStatus: document.getElementById("hole-save-status"),
  holeParDisplay: document.getElementById("hole-par-display"),
  holeYardageDisplay: document.getElementById("hole-yardage-display"),
  holeSiDisplay: document.getElementById("hole-si-display"),
  valStrokes: document.getElementById("val-strokes"),
  valPutts: document.getElementById("val-putts"),
  valPenalties: document.getElementById("val-penalties"),
  toggleGir: document.getElementById("toggle-gir"),
  toggleFairway: document.getElementById("toggle-fairway"),
  fairwayToggleLabel: document.getElementById("fairway-toggle-label"),
  toggleWater: document.getElementById("toggle-water"),
  toggleOb: document.getElementById("toggle-ob"),
  btnPrevHole: document.getElementById("btn-prev-hole"),
  btnNextHole: document.getElementById("btn-next-hole"),
  btnSaveHole: document.getElementById("btn-save-hole"),
  btnRunAnalysis: document.getElementById("btn-run-analysis"),
  btnToggleSummary: document.getElementById("btn-toggle-summary"),
  fullScorecardDrawer: document.getElementById("full-scorecard-drawer"),
  scorecardTbody: document.getElementById("scorecard-tbody"),

  // Rounds
  roundsSortSelect: document.getElementById("rounds-sort-select"),
  savedRoundsList: document.getElementById("saved-rounds-list"),
  btnRoundsNew: document.getElementById("btn-rounds-new"),

  // Read-Only Round Viewer Modal
  roundViewerModal: document.getElementById("round-viewer-modal"),
  viewerBackdrop: document.getElementById("viewer-backdrop"),
  btnViewerClose: document.getElementById("btn-viewer-close"),
  viewerSubtitle: document.getElementById("viewer-subtitle"),
  viewerTitle: document.getElementById("viewer-title"),
  viewerStats: document.getElementById("viewer-stats"),
  viewerNotes: document.getElementById("viewer-notes"),
  viewerTabScorecard: document.getElementById("viewer-tab-scorecard"),
  viewerTabAnalysis: document.getElementById("viewer-tab-analysis"),
  viewerPanelScorecard: document.getElementById("viewer-panel-scorecard"),
  viewerPanelAnalysis: document.getElementById("viewer-panel-analysis"),
  viewerScorecardTbody: document.getElementById("viewer-scorecard-tbody"),
  btnViewerEdit: document.getElementById("btn-viewer-edit"),
  btnViewerDebrief: document.getElementById("btn-viewer-debrief"),

  // Debrief
  debriefEmpty: document.getElementById("debrief-empty"),
  debriefContent: document.getElementById("debrief-content"),
  btnGoSetup: document.getElementById("btn-go-setup"),
  btnDebriefScorecard: document.getElementById("btn-debrief-scorecard"),
  btnReanalyze: document.getElementById("btn-reanalyze"),
  roundTitle: document.getElementById("debrief-round-title"),
  roundSubtitle: document.getElementById("debrief-round-subtitle"),
  overallRiskBadge: document.getElementById("overall-risk-badge"),
  drivingRiskBadge: document.getElementById("driving-risk-badge"),
  drivingRiskText: document.getElementById("driving-risk-text"),
  drivingMetrics: document.getElementById("driving-metrics"),
  puttingRiskBadge: document.getElementById("putting-risk-badge"),
  puttingRiskText: document.getElementById("putting-risk-text"),
  puttingMetrics: document.getElementById("putting-metrics"),
  scoringRiskBadge: document.getElementById("scoring-risk-badge"),
  scoringRiskText: document.getElementById("scoring-risk-text"),
  scoringMetrics: document.getElementById("scoring-metrics"),
  debriefDiagnosticPanel: document.getElementById("debrief-diagnostic-panel"),
  debriefPlanPanel: document.getElementById("debrief-plan-panel"),
  debriefPrevBtn: document.getElementById("debrief-prev-btn"),
  debriefNextBtn: document.getElementById("debrief-next-btn"),
  debriefDeckViewport: document.getElementById("debrief-deck-viewport"),
  debriefDeckTrack: document.getElementById("debrief-deck-track"),
  debriefDeckTabs: document.querySelectorAll("#debrief-deck-tabs .deck-tab"),
  debriefDeckDots: document.querySelectorAll("#debrief-deck-dots .deck-dot"),
  chatRoundScope: document.getElementById("chat-round-scope"),
  chatMessages: document.getElementById("chat-messages"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
  btnChatSend: document.getElementById("btn-chat-send"),
  promptChips: document.querySelectorAll(".prompt-chip"),
};

// ── Boot & Hard 503 Health Gate ─────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  el.playedAtInput.value = new Date().toISOString().split("T")[0];
  setUnauthorizedHandler((msg) => handleForcedSignOut(msg));
  setServiceDownHandler((code, msg) => showServiceDown(code, msg));
  bindEvents();
  bootApp();
});

async function bootApp() {
  try {
    const health = await checkHealth();
    if (!health || health.status !== "healthy") {
      showServiceDown(503, "Service is temporarily unavailable. Please try again shortly.");
      return;
    }
  } catch (err) {
    showServiceDown(err.status || 503, "Golf Intelligence is temporarily unavailable. Please check back soon.");
    return;
  }

  el.serviceDownScreen.classList.add("hidden");
  el.appShell.classList.remove("hidden");

  await Promise.all([loadAuthConfig(), loadCourses()]);
  await restoreSession();
}

function showServiceDown(code, message) {
  el.appShell.classList.add("hidden");
  el.serviceDownScreen.classList.remove("hidden");
  el.serviceErrorCode.textContent = String(code || 503);
  if (message) el.serviceErrorMessage.textContent = message;
}

// ── Floating Toast (never breaks or shifts layout) ──────────────────────────
function showToast(message, type = "info", duration = 2600) {
  if (!message) return;
  clearTimeout(state.toastTimer);
  el.toastPill.textContent = message;
  el.toastPill.className = `toast-pill toast-${type} is-visible`;
  state.toastTimer = setTimeout(() => {
    el.toastPill.classList.remove("is-visible");
    setTimeout(() => el.toastPill.classList.add("hidden"), 250);
  }, duration);
}

// ── Touch/Pointer Swipe Helper ──────────────────────────────────────────────
function bindSwipeGesture(surfaceEl, onSwipeLeft, onSwipeRight) {
  if (!surfaceEl) return;
  let startX = null;
  let startY = null;

  surfaceEl.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 && e.pointerType === "mouse") return;
    if (e.target.closest("input, textarea, button, a, .chat-messages")) return;
    startX = e.clientX;
    startY = e.clientY;
  });

  surfaceEl.addEventListener("pointerup", (e) => {
    if (startX === null) return;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    startX = null;
    startY = null;
    if (Math.abs(dx) >= 48 && Math.abs(dx) > Math.abs(dy) * 1.25) {
      if (dx < 0) onSwipeLeft();
      else onSwipeRight();
    }
  });

  surfaceEl.addEventListener("pointercancel", () => {
    startX = null;
    startY = null;
  });
}

function bindEvents() {
  el.btnRetryService.addEventListener("click", () => bootApp());

  el.navButtons.forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  el.stageSteps.forEach((step) => {
    step.addEventListener("click", () => {
      if (step.dataset.step) switchView(step.dataset.step);
    });
  });

  document.addEventListener("keydown", (e) => {
    if (!state.user || e.target.closest("input, textarea")) return;
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const dir = e.key === "ArrowRight" ? 1 : -1;
    if (state.activeView === "setup") selectCourse(state.courseIndex + dir, true);
    else if (state.activeView === "scorecard" && state.activeRound) selectHole(state.activeHoleNumber + dir, dir > 0 ? "next" : "prev");
    else if (state.activeView === "debrief" && state.activeAnalysis) goToDebriefSlide(state.debriefSlideIndex + dir);
  });

  el.btnLogout.addEventListener("click", () => handleLogout());
  if (el.btnBrandHome) {
    el.btnBrandHome.addEventListener("click", () => {
      if (state.user) switchView("setup");
    });
  }
  el.userChip.addEventListener("click", () => openProfileView());

  el.profHandGroup.querySelectorAll(".par-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      state.profileHand = pill.dataset.hand;
      el.profHandGroup.querySelectorAll(".par-pill").forEach((p) => p.classList.toggle("is-selected", p === pill));
    });
  });

  el.profUsername.addEventListener("input", () => {
    clearTimeout(state.usernameCheckTimer);
    const val = el.profUsername.value.trim();
    if (!val) {
      setUsernameStatus("Enter a username (3–32 chars)", "error", false);
      return;
    }
    setUsernameStatus("Checking availability…", "checking", false);
    state.usernameCheckTimer = setTimeout(() => runUsernameCheck(val), 350);
  });

  el.btnCheckUsername.addEventListener("click", async () => {
    clearTimeout(state.usernameCheckTimer);
    await runUsernameCheck(el.profUsername.value.trim());
  });

  el.btnEditProfile.addEventListener("click", () => setProfileEditMode(true));
  el.btnCancelEditProfile.addEventListener("click", () => {
    populateProfileView();
    setProfileEditMode(false);
  });

  el.profileForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await handleSaveProfile();
  });

  // Course carousel arrows + snap scroll tracking
  el.coursePrevBtn.addEventListener("click", () => selectCourse(state.courseIndex - 1, true));
  el.courseNextBtn.addEventListener("click", () => selectCourse(state.courseIndex + 1, true));

  let scrollDebounce = null;
  el.courseViewport.addEventListener("scroll", () => {
    clearTimeout(scrollDebounce);
    scrollDebounce = setTimeout(() => {
      const cards = Array.from(el.courseViewport.querySelectorAll(".course-slide-card"));
      if (!cards.length) return;
      const center = el.courseViewport.scrollLeft + el.courseViewport.clientWidth / 2;
      let bestIdx = 0;
      let bestDist = Infinity;
      cards.forEach((card, i) => {
        const cardCenter = card.offsetLeft + card.offsetWidth / 2;
        const dist = Math.abs(cardCenter - center);
        if (dist < bestDist) {
          bestDist = dist;
          bestIdx = i;
        }
      });
      if (bestIdx !== state.courseIndex) {
        selectCourse(bestIdx, false);
      }
    }, 90);
  });

  el.formatCardsGrid.querySelectorAll(".format-card").forEach((card) => {
    card.addEventListener("click", () => {
      state.holeFormat = normalizeHoleFormat(card.dataset.format);
      el.formatCardsGrid.querySelectorAll(".format-card").forEach((c) => c.classList.toggle("is-selected", c === card));
      updateSetupSummary();
    });
  });

  el.setupForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await handleCreateDraftRound();
  });

  // Scorecard
  el.btnEmptyNewRound.addEventListener("click", () => switchView("setup"));
  el.btnEmptySavedRounds.addEventListener("click", () => switchView("rounds"));
  el.btnBackSetup.addEventListener("click", () => switchView("setup"));
  el.btnPrevHole.addEventListener("click", () => selectHole(state.activeHoleNumber - 1, "prev"));
  el.btnNextHole.addEventListener("click", () => selectHole(state.activeHoleNumber + 1, "next"));
  bindSwipeGesture(
    el.holeEditorCard,
    () => selectHole(state.activeHoleNumber + 1, "next"),
    () => selectHole(state.activeHoleNumber - 1, "prev")
  );

  document.querySelectorAll(".stepper-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const hole = getActiveHole();
      if (!hole) return;
      const field = btn.dataset.field;
      const delta = Number(btn.dataset.delta);
      if (field === "strokes") {
        hole.strokes = Math.max(1, Math.min(20, Number(hole.strokes) + delta));
        if (hole.putts > hole.strokes) hole.putts = hole.strokes;
        if (hole.penalty_strokes >= hole.strokes) hole.penalty_strokes = Math.max(0, hole.strokes - 1);
      } else if (field === "putts") {
        hole.putts = Math.max(0, Math.min(hole.strokes, Number(hole.putts) + delta));
      } else if (field === "penalty_strokes") {
        hole.penalty_strokes = Math.max(0, Math.min(Math.max(0, hole.strokes - 1), Number(hole.penalty_strokes || 0) + delta));
      }
      markHoleDirtyAndAutosave(hole.hole_number);
      updateHoleEditorDisplay();
      refreshLiveTotalsAndGrid();
    });
  });

  [
    [el.toggleGir, "gir"],
    [el.toggleFairway, "fairway_hit"],
    [el.toggleWater, "water_hazard"],
    [el.toggleOb, "out_of_bounds"],
  ].forEach(([btn, key]) => {
    btn.addEventListener("click", () => {
      const hole = getActiveHole();
      if (!hole) return;
      if (key === "fairway_hit" && Number(hole.par) === 3) return;
      hole[key] = !hole[key];
      if (key === "gir") hole.chips = hole.gir ? 0 : 1;
      markHoleDirtyAndAutosave(hole.hole_number);
      updateHoleEditorDisplay();
      refreshLiveTotalsAndGrid();
    });
  });

  // Flush unsaved hole changes immediately if app closes, locks, or regains signal
  window.addEventListener("pagehide", () => flushDirtyHoles({ keepalive: true }));
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") flushDirtyHoles({ keepalive: true });
  });
  window.addEventListener("online", () => {
    flushDirtyHoles();
  });

  el.holeEditorForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await handleSaveHole();
  });

  el.btnRunAnalysis.addEventListener("click", async () => handleRunAnalysis());

  el.btnToggleSummary.addEventListener("click", () => {
    state.summaryOpen = !state.summaryOpen;
    el.fullScorecardDrawer.classList.toggle("hidden", !state.summaryOpen);
    el.btnToggleSummary.setAttribute("aria-expanded", String(state.summaryOpen));
    el.btnToggleSummary.textContent = state.summaryOpen
      ? "Hide Full Scorecard Summary ▴"
      : "Show Full Scorecard Summary ▾";
    if (state.summaryOpen) {
      retriggerAnimation(el.fullScorecardDrawer, "view-enter");
      el.fullScorecardDrawer.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  });

  // Rounds & Read-Only Viewer
  el.btnRoundsNew.addEventListener("click", () => switchView("setup"));
  if (el.roundsSortSelect) {
    el.roundsSortSelect.addEventListener("change", () => {
      state.roundsSort = el.roundsSortSelect.value || "in_progress";
      renderCurrentRoundsList();
    });
  }
  if (el.btnToggleCourseSearch && el.courseSearchBar && el.courseSearchInput) {
    el.btnToggleCourseSearch.addEventListener("click", () => {
      const opening = el.courseSearchBar.classList.contains("hidden");
      el.courseSearchBar.classList.toggle("hidden", !opening);
      el.btnToggleCourseSearch.setAttribute("aria-expanded", String(opening));
      if (opening) {
        el.courseSearchInput.focus();
      } else if (state.courseFilter) {
        state.courseFilter = "";
        el.courseSearchInput.value = "";
        if (el.btnClearCourseSearch) el.btnClearCourseSearch.classList.add("hidden");
        renderCourseCarousel();
        if (getFilteredCourses().length) selectCourse(0, false);
      }
    });
    el.courseSearchInput.addEventListener("input", () => {
      state.courseFilter = el.courseSearchInput.value.trim().toLowerCase();
      if (el.btnClearCourseSearch) el.btnClearCourseSearch.classList.toggle("hidden", !state.courseFilter);
      renderCourseCarousel();
      if (getFilteredCourses().length) selectCourse(0, false);
      else el.courseCounter.textContent = "0 / 0";
    });
  }
  if (el.btnClearCourseSearch && el.courseSearchInput) {
    el.btnClearCourseSearch.addEventListener("click", () => {
      state.courseFilter = "";
      el.courseSearchInput.value = "";
      el.btnClearCourseSearch.classList.add("hidden");
      renderCourseCarousel();
      if (getFilteredCourses().length) selectCourse(0, false);
      el.courseSearchInput.focus();
    });
  }
  el.btnViewerClose.addEventListener("click", () => closeRoundViewer());
  el.viewerBackdrop.addEventListener("click", () => closeRoundViewer());
  el.viewerTabScorecard.addEventListener("click", () => setViewerTab("scorecard"));
  el.viewerTabAnalysis.addEventListener("click", () => setViewerTab("analysis"));
  el.btnViewerEdit.addEventListener("click", () => {
    const rid = state.viewerRoundId;
    closeRoundViewer();
    if (rid) loadExistingRound(rid, "scorecard");
  });
  el.btnViewerDebrief.addEventListener("click", () => {
    const rid = state.viewerRoundId;
    closeRoundViewer();
    if (rid) loadExistingRound(rid, "debrief");
  });

  // Debrief
  el.btnGoSetup.addEventListener("click", () => switchView("setup"));
  el.btnDebriefScorecard.addEventListener("click", () => switchView("scorecard"));
  el.btnReanalyze.addEventListener("click", async () => handleRunAnalysis());
  el.debriefPrevBtn.addEventListener("click", () => goToDebriefSlide(state.debriefSlideIndex - 1));
  el.debriefNextBtn.addEventListener("click", () => goToDebriefSlide(state.debriefSlideIndex + 1));
  el.debriefDeckTabs.forEach((tab) => tab.addEventListener("click", () => goToDebriefSlide(Number(tab.dataset.slide))));
  el.debriefDeckDots.forEach((dot) => dot.addEventListener("click", () => goToDebriefSlide(Number(dot.dataset.slide))));
  bindSwipeGesture(
    el.debriefDeckViewport,
    () => goToDebriefSlide(state.debriefSlideIndex + 1),
    () => goToDebriefSlide(state.debriefSlideIndex - 1)
  );

  // Chat
  el.chatForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const message = el.chatInput.value.trim();
    if (!message) return;
    el.chatInput.value = "";
    await handleSendChat(message);
  });
  el.promptChips.forEach((chip) => {
    chip.addEventListener("click", async () => handleSendChat(chip.dataset.prompt));
  });
}

// ── Google Sign-In Only ─────────────────────────────────────────────────────
async function loadAuthConfig() {
  try {
    const cfg = await getAuthConfig();
    if (cfg.google_enabled && cfg.google_client_id) {
      el.googleAuthHint.textContent = "Sign in securely with your Google account.";
      setupGoogleButton(cfg.google_client_id);
    } else {
      el.googleAuthHint.textContent = "Google Sign-In is not configured. Set GOOGLE_CLIENT_ID in .env.";
    }
  } catch {
    el.googleAuthHint.textContent = "Unable to load Google Sign-In configuration.";
  }
}

function setupGoogleButton(clientId) {
  const tryInit = () => {
    if (state.googleRendered) return true;
    if (!window.google?.accounts?.id) return false;

    window.google.accounts.id.initialize({
      client_id: clientId,
      callback: async (response) => {
        if (!response?.credential) return;
        el.authErrorMsg.classList.add("hidden");
        try {
          const data = await loginWithGoogle(response.credential);
          onAuthenticated(data.user, `Welcome, ${data.user.full_name.split(" ")[0]}`);
        } catch (err) {
          el.authErrorMsg.textContent = err.message;
          el.authErrorMsg.classList.remove("hidden");
        }
      },
    });

    el.googleBtnSlot.classList.remove("hidden");
    el.googleFallbackBtn.classList.add("hidden");
    window.google.accounts.id.renderButton(el.googleBtnSlot, {
      theme: "filled_black",
      size: "large",
      shape: "pill",
      text: "continue_with",
      width: 280,
    });
    state.googleRendered = true;
    return true;
  };

  if (!tryInit()) {
    let attempts = 0;
    const timer = setInterval(() => {
      attempts += 1;
      if (tryInit() || attempts > 24) clearInterval(timer);
    }, 250);
  }
}

function clearSessionBootFlag() {
  document.documentElement.classList.remove("has-session");
}

function renderResumeRoundBanner(rounds = null) {
  if (!el.resumeRoundBanner) return;

  // Prefer the currently loaded active incomplete round (includes unsaved local state)
  let target = null;
  if (state.activeRound && state.activeRound.analysis_status !== "analyzed") {
    const total = state.holes.length || 18;
    const saved = state.savedHoles ? state.savedHoles.size : 0;
    const unsaved = state.dirtyHoles ? state.dirtyHoles.size : 0;
    target = {
      id: state.activeRound.id,
      courseName: state.activeRound.courses?.name || "Active Round",
      subtitle: `#${state.activeRound.id} • ${saved}/${total} saved${unsaved ? ` • ${unsaved} pending sync` : ""}`,
      isLocalActive: true,
    };
  } else if (Array.isArray(rounds)) {
    const open = rounds.find((r) => r.analysis_status !== "analyzed");
    if (open) {
      target = {
        id: open.id,
        courseName: open.courses?.name || `Course #${open.course_id || 1}`,
        subtitle: `#${open.id} • ${open.played_at || ""} • ${open.tee_key || "White"}`,
        isLocalActive: false,
      };
    }
  }

  if (!target) {
    el.resumeRoundBanner.classList.add("hidden");
    el.resumeRoundBanner.innerHTML = "";
    return;
  }

  el.resumeRoundBanner.classList.remove("hidden");
  el.resumeRoundBanner.innerHTML = `
    <div class="resume-banner-text">
      <span class="badge badge-medium">IN PROGRESS</span>
      <strong>${target.courseName.replace(/</g, "&lt;")}</strong>
      <span class="ios-sublabel">${target.subtitle}</span>
    </div>
    <button type="button" id="btn-resume-banner-continue" class="btn btn-primary btn-pill btn-sm">
      Continue →
    </button>
  `;
  const btn = document.getElementById("btn-resume-banner-continue");
  if (btn) {
    btn.addEventListener("click", () => {
      if (target.isLocalActive) switchView("scorecard");
      else loadExistingRound(target.id, "scorecard");
    });
  }
}

async function restoreSession() {
  if (!getAuthToken()) {
    clearSessionBootFlag();
    renderSignedOutUI();
    return;
  }
  try {
    const res = await getCurrentUser();
    onAuthenticated(res.user, null, res.stats);
  } catch {
    clearAuthToken();
    clearSessionBootFlag();
    renderSignedOutUI();
  }
}

// ── Dual-Layer Draft Backup (localStorage + Debounced DB Auto-Save) ─────────
function getDraftStorageKey(userId = state.user?.id) {
  return userId ? `golf_engine_draft_v1:${userId}` : null;
}

function setSaveStatus(text, tone = "ok") {
  if (!el.holeSaveStatus) return;
  el.holeSaveStatus.textContent = text;
  el.holeSaveStatus.className = `save-status is-${tone}`;
}

function persistLocalDraft() {
  const key = getDraftStorageKey();
  if (!key || !state.activeRound || !state.holes.length) return;
  try {
    window.localStorage.setItem(
      key,
      JSON.stringify({
        roundId: state.activeRound.id,
        holeFormat: state.holeFormat,
        holeNumber: state.activeHoleNumber,
        holes: state.holes,
        savedHoles: Array.from(state.savedHoles || []),
        dirtyHoles: Array.from(state.dirtyHoles || []),
        updatedAt: Date.now(),
      })
    );
  } catch {
    // Ignore storage quota errors
  }
}

function loadLocalDraft(userId = state.user?.id) {
  const key = getDraftStorageKey(userId);
  if (!key) return null;
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function clearLocalDraft(roundId = null) {
  const key = getDraftStorageKey();
  if (!key) return;
  try {
    if (roundId != null) {
      const existing = loadLocalDraft();
      if (existing && Number(existing.roundId) !== Number(roundId)) return;
    }
    window.localStorage.removeItem(key);
  } catch {
    // Ignore
  }
}

function markHoleDirtyAndAutosave(holeNumber) {
  if (!state.activeRound) return;
  if (!state.dirtyHoles) state.dirtyHoles = new Set();
  state.dirtyHoles.add(Number(holeNumber));
  persistLocalDraft();
  setSaveStatus("Saving…", "saving");

  clearTimeout(state.autosaveTimer);
  state.autosaveTimer = setTimeout(() => flushDirtyHoles(), 550);
}

function updateHoleSaveStatusForActive() {
  const holeNum = Number(state.activeHoleNumber);
  if (state.dirtyHoles?.has(holeNum)) {
    setSaveStatus(navigator.onLine ? "Saving…" : "Saved offline", navigator.onLine ? "saving" : "offline");
  } else if (state.savedHoles?.has(holeNum)) {
    setSaveStatus("Saved ✓", "ok");
  } else {
    setSaveStatus("Not saved", "unsaved");
  }
}

async function flushDirtyHoles({ keepalive = false } = {}) {
  if (!state.activeRound || !state.dirtyHoles || state.dirtyHoles.size === 0) return;
  clearTimeout(state.autosaveTimer);
  const roundId = state.activeRound.id;
  const toSync = Array.from(state.dirtyHoles);
  if (!state.savedHoles) state.savedHoles = new Set();
  let failed = false;

  for (const hNum of toSync) {
    const hole = state.holes.find((h) => Number(h.hole_number) === Number(hNum));
    if (!hole) {
      state.dirtyHoles.delete(hNum);
      continue;
    }
    try {
      await upsertHoleScore(roundId, hNum, hole, { keepalive });
      state.dirtyHoles.delete(hNum);
      state.savedHoles.add(Number(hNum));
    } catch {
      failed = true;
    }
  }

  persistLocalDraft();
  if (failed) {
    setSaveStatus("Saved offline", "offline");
  } else {
    updateHoleSaveStatusForActive();
  }
  refreshLiveTotalsAndGrid();
}

function mergeScoresWithTemplate(holeCount, dbScores, courseHoles, matchedTee) {
  const base = buildHolesTemplate(holeCount);
  const byNum = new Map();
  (dbScores || []).forEach((s) => {
    const ch = courseHoles.find((h) => Number(h.hole_number) === Number(s.hole_number));
    const par = s.par || ch?.par || 4;
    let yardage = s.yardage || (par === 3 ? 165 : par === 5 ? 520 : 385);
    if (!s.yardage && ch?.course_hole_tees?.length) {
      const tm = matchedTee ? ch.course_hole_tees.find((t) => Number(t.tee_id) === Number(matchedTee.id)) : null;
      yardage = tm?.yardage || ch.course_hole_tees[0].yardage || yardage;
    }
    byNum.set(Number(s.hole_number), { ...s, par, yardage });
  });
  return base.map((tpl) => byNum.get(Number(tpl.hole_number)) || tpl);
}

async function tryResumeDraftRound() {
  const draft = loadLocalDraft();
  if (!draft?.roundId) return false;

  try {
    const round = await getRoundDetails(draft.roundId);
    // Do not auto-reopen rounds that have already been analyzed
    if (round.analysis_status === "analyzed") {
      clearLocalDraft(draft.roundId);
      return false;
    }

    if (round.course_id) state.activeCourseDetails = await getCourseDetails(round.course_id);
    const courseHoles = state.activeCourseDetails?.holes || [];
    const matchedTee = (state.activeCourseDetails?.tees || []).find(
      (t) => t.name.toLowerCase() === String(round.tee_key || "").toLowerCase()
    );
    state.selectedTee = matchedTee || state.selectedTee;
    state.activeRound = round;

    const dbScores = round.scores || [];
    const maxDbHole = dbScores.reduce((m, s) => Math.max(m, Number(s.hole_number) || 0), 0);
    const minDbHole = dbScores.length ? dbScores.reduce((m, s) => Math.min(m, Number(s.hole_number) || 18), 18) : 1;
    let inferredFormat = normalizeHoleFormat(draft.holeFormat || round.holes_played_type);
    if (!draft.holeFormat && round.holes_played_type === "back_9") inferredFormat = "back_9";
    else if (!draft.holeFormat && dbScores.length === 9 && minDbHole >= 10) inferredFormat = "back_9";
    else if (!draft.holeFormat && dbScores.length === 9 && maxDbHole <= 9) inferredFormat = "front_9";
    state.holeFormat = inferredFormat;

    const merged = mergeScoresWithTemplate(inferredFormat, dbScores, courseHoles, matchedTee);
    const dirtySet = new Set((draft.dirtyHoles || []).map(Number));
    const savedSet = Array.isArray(draft.savedHoles)
      ? new Set(draft.savedHoles.map(Number))
      : new Set(dbScores.map((s) => Number(s.hole_number)));
    // Always include holes that genuinely exist in the database
    dbScores.forEach((s) => savedSet.add(Number(s.hole_number)));

    if (Array.isArray(draft.holes) && draft.holes.length) {
      draft.holes.forEach((dh) => {
        if (dirtySet.has(Number(dh.hole_number))) {
          const idx = merged.findIndex((h) => Number(h.hole_number) === Number(dh.hole_number));
          if (idx >= 0) merged[idx] = { ...merged[idx], ...dh };
        }
      });
    }

    state.holes = merged;
    state.savedHoles = savedSet;
    state.dirtyHoles = dirtySet;
    if (!state.holes.length) return false;
    const minH = Number(state.holes[0].hole_number);
    const maxH = Number(state.holes[state.holes.length - 1].hole_number);
    state.activeHoleNumber = Math.max(minH, Math.min(maxH, Number(draft.holeNumber || minH)));
    openScoringWorkspace();
    switchView("scorecard");

    if (dirtySet.size > 0) {
      await flushDirtyHoles();
    } else {
      updateHoleSaveStatusForActive();
    }
    showToast(`Resumed at Hole ${state.activeHoleNumber}`, "info");
    return true;
  } catch {
    return false;
  }
}

async function onAuthenticated(user, welcomeToast, stats = null) {
  document.documentElement.classList.add("has-session");
  state.user = user;
  state.profileStats = stats || state.profileStats || { total_rounds: 0, best_18: null, avg_18: null, total_birdies: 0 };
  el.desktopNav.classList.remove("hidden");
  el.mobileTabbar.classList.remove("hidden");
  el.userChip.classList.remove("hidden");
  renderAvatarInto(el.userAvatar, user);
  el.userDisplayName.textContent = (user.full_name || "Golfer").split(" ")[0];

  if (welcomeToast) showToast(welcomeToast, "success");
  const resumed = await tryResumeDraftRound();
  if (!resumed) {
    switchView("setup");
  }
  await loadSavedRounds();
  renderResumeRoundBanner(state.lastRoundsList || null);
}

function renderAvatarInto(container, user) {
  const initial = (user.full_name || user.email || "G").trim().charAt(0).toUpperCase();
  if (user.avatar_url) {
    container.textContent = "";
    const img = document.createElement("img");
    img.src = user.avatar_url;
    img.alt = user.full_name || "Profile photo";
    img.referrerPolicy = "no-referrer"; // Required so lh3.googleusercontent.com serves the photo without 403
    img.decoding = "async";
    img.onerror = () => {
      container.textContent = initial;
    };
    container.appendChild(img);
  } else {
    container.textContent = initial;
  }
}

function setProfileEditMode(editing) {
  el.profileDetailsCard.classList.toggle("hidden", editing);
  el.profileForm.classList.toggle("hidden", !editing);
  retriggerAnimation(editing ? el.profileForm : el.profileDetailsCard, "view-enter");
}

async function openProfileView() {
  if (!state.user) return;
  switchView("profile");
  try {
    const res = await getCurrentUser();
    state.user = res.user;
    state.profileStats = res.stats || state.profileStats;
  } catch {
    // Use cached profile if transient error
  }
  populateProfileView();
  setProfileEditMode(false);
}

function populateProfileView() {
  const u = state.user;
  const s = state.profileStats || {};
  if (!u) return;

  renderAvatarInto(el.profileAvatar, u);
  el.profileFullNameDisplay.textContent = u.full_name || "Golfer";
  el.profileEmailDisplay.textContent = u.email || "";
  el.profileMetaDisplay.textContent = [
    u.username ? `@${u.username}` : null,
    u.member_since ? `Member since ${u.member_since}` : null,
  ].filter(Boolean).join(" • ");

  el.profStatRounds.textContent = String(s.total_rounds ?? 0);
  el.profStatBest.textContent = s.best_18 != null ? String(s.best_18) : "—";
  el.profStatAvg.textContent = s.avg_18 != null ? String(s.avg_18) : "—";
  el.profStatBirdies.textContent = String(s.total_birdies ?? 0);

  // Populate Read-Only Details Card
  const homeCourse = state.courses.find((c) => Number(c.id) === Number(u.home_course_id));
  el.profViewUsername.textContent = u.username ? `@${u.username}` : "Not set";
  el.profViewHandicap.textContent = u.handicap_index != null ? String(u.handicap_index) : "—";
  el.profViewHomeCourse.textContent = homeCourse ? homeCourse.name : "Not set";
  el.profViewHand.textContent = u.dominant_hand === "left" ? "Left-Handed" : "Right-Handed";
  el.profViewPhone.textContent = u.phone || "Not added";
  el.profViewCity.textContent = u.city || "Not added";
  el.profViewBio.textContent = u.bio || "Not added";

  el.profFullname.value = u.full_name || "";
  el.profUsername.value = u.username || "";
  state.usernameAvailable = true;
  setUsernameStatus(u.username ? "Your current username" : "Choose a unique username", u.username ? "ok" : "checking", Boolean(u.username));
  el.profHandicap.value = u.handicap_index != null ? String(u.handicap_index) : "18.0";
  el.profPhone.value = u.phone || "";
  el.profCity.value = u.city || "";
  el.profBio.value = u.bio || "";

  state.profileHand = u.dominant_hand === "left" ? "left" : "right";
  el.profHandGroup.querySelectorAll(".par-pill").forEach((p) => {
    p.classList.toggle("is-selected", p.dataset.hand === state.profileHand);
  });

  state.profileHomeCourseId = u.home_course_id ? Number(u.home_course_id) : null;
  el.profHomeCoursePills.innerHTML = "";
  state.courses.forEach((c) => {
    const pill = document.createElement("button");
    pill.type = "button";
    pill.className = `course-pill ${Number(c.id) === state.profileHomeCourseId ? "is-selected" : ""}`;
    pill.textContent = c.name.split(" (")[0];
    pill.addEventListener("click", () => {
      state.profileHomeCourseId = Number(c.id);
      el.profHomeCoursePills.querySelectorAll(".course-pill").forEach((p) => p.classList.toggle("is-selected", p === pill));
    });
    el.profHomeCoursePills.appendChild(pill);
  });
}

function setUsernameStatus(text, tone, allowSave) {
  el.profUsernameStatus.textContent = text;
  el.profUsernameStatus.className = `username-status is-${tone}`;
  state.usernameAvailable = allowSave;
  el.btnSaveProfile.disabled = !allowSave;
}

async function runUsernameCheck(rawUsername) {
  const uname = String(rawUsername || "").trim();
  if (!uname) {
    setUsernameStatus("Enter a username (3–32 chars)", "error", false);
    return false;
  }
  el.btnCheckUsername.disabled = true;
  setUsernameStatus("Checking availability…", "checking", false);
  try {
    const res = await checkUsernameAvailability(uname);
    // Ignore stale response if user kept typing
    if (el.profUsername.value.trim() !== uname) return false;
    if (res.available) {
      setUsernameStatus(`✓ ${res.message}`, "ok", true);
      return true;
    }
    setUsernameStatus(`✕ ${res.message}`, "error", false);
    return false;
  } catch (err) {
    setUsernameStatus(`Could not check: ${err.message}`, "error", false);
    return false;
  } finally {
    el.btnCheckUsername.disabled = false;
  }
}

async function handleSaveProfile() {
  if (!state.user) return;
  const desiredUsername = el.profUsername.value.trim();
  if (state.usernameAvailable === false) {
    const ok = await runUsernameCheck(desiredUsername);
    if (!ok) {
      showToast("Pick an available username first", "error");
      return;
    }
  }
  el.btnSaveProfile.disabled = true;
  el.btnSaveProfile.textContent = "Saving…";
  try {
    const payload = {
      full_name: el.profFullname.value.trim(),
      username: el.profUsername.value.trim(),
      handicap_index: Number(el.profHandicap.value),
      phone: el.profPhone.value.trim(),
      city: el.profCity.value.trim(),
      dominant_hand: state.profileHand || "right",
      bio: el.profBio.value.trim(),
    };
    if (state.profileHomeCourseId) payload.home_course_id = state.profileHomeCourseId;

    const res = await updateProfile(payload);
    state.user = res.user;
    state.profileStats = res.stats || state.profileStats;
    el.userDisplayName.textContent = (state.user.full_name || "Golfer").split(" ")[0];
    populateProfileView();
    setProfileEditMode(false);
    showToast("Profile saved", "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    el.btnSaveProfile.disabled = false;
    el.btnSaveProfile.textContent = "Save Profile";
  }
}

function renderSignedOutUI() {
  clearSessionBootFlag();
  state.user = null;
  state.activeRound = null;
  state.holes = [];
  state.savedHoles = new Set();
  state.dirtyHoles = new Set();
  renderResumeRoundBanner(null);
  state.activeAnalysis = null;
  el.desktopNav.classList.add("hidden");
  el.mobileTabbar.classList.add("hidden");
  el.userChip.classList.add("hidden");
  el.stageStepper.classList.add("hidden");
  el.scoringWorkspace.classList.add("hidden");
  el.scorecardEmpty.classList.remove("hidden");
  el.debriefContent.classList.add("hidden");
  el.debriefEmpty.classList.remove("hidden");
  switchView("auth");
}

function handleForcedSignOut(reason) {
  renderSignedOutUI();
  showToast(reason || "Please sign in again", "info");
}

function handleLogout() {
  clearAuthToken();
  renderSignedOutUI();
  showToast("Signed out", "info");
}

// ── Navigation & Animations ─────────────────────────────────────────────────
function retriggerAnimation(node, className) {
  if (!node) return;
  node.classList.remove(className);
  void node.offsetWidth;
  node.classList.add(className);
}

function switchView(viewName) {
  if (!state.user && viewName !== "auth") viewName = "auth";
  state.activeView = viewName;

  el.navButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });

  el.views.forEach((sec) => {
    const isTarget = sec.id === `view-${viewName}`;
    sec.classList.toggle("active", isTarget);
    if (isTarget) retriggerAnimation(sec, "view-enter");
  });

  const showStepper = Boolean(state.user) && ["setup", "scorecard", "debrief"].includes(viewName);
  el.stageStepper.classList.toggle("hidden", !showStepper);
  if (showStepper) {
    const order = ["setup", "scorecard", "debrief"];
    const activeIdx = order.indexOf(viewName);
    el.stageSteps.forEach((step) => {
      const idx = order.indexOf(step.dataset.step);
      step.classList.toggle("is-active", idx === activeIdx);
      step.classList.toggle("is-complete", idx < activeIdx);
    });
  }

  window.scrollTo({ top: 0, behavior: "smooth" });
  if (viewName === "rounds" && state.user) loadSavedRounds();
}

// ── Courses Peek Carousel + 1-Tap Quick Pills ───────────────────────────────
async function loadCourses() {
  try {
    state.courses = await getCourses();
    renderCourseCarousel();
    if (state.courses.length > 0) await selectCourse(0, false);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function getFilteredCourses() {
  const q = (state.courseFilter || "").trim().toLowerCase();
  if (!q) return state.courses;
  return state.courses.filter((c) => {
    const hay = [c.name, c.slug, c.city, c.region, c.country, c.location].filter(Boolean).join(" ").toLowerCase();
    return hay.includes(q);
  });
}

function escapeText(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function renderCourseCarousel() {
  const list = getFilteredCourses();
  el.courseViewport.innerHTML = "";
  el.courseQuickPills.innerHTML = "";

  if (!list.length) {
    el.courseViewport.innerHTML = `<div class="course-slide-card" style="text-align:center;"><p class="ios-sublabel">No courses match "${escapeText(state.courseFilter)}".</p></div>`;
    return;
  }

  list.forEach((c, idx) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "course-slide-card";
    card.innerHTML = `
      <div class="course-card-top">
        <span class="course-card-loc"></span>
        <span class="course-selected-badge">Selected ✓</span>
      </div>
      <h3></h3>
      <p class="course-card-desc"></p>
      <div class="course-card-chips">
        <span class="course-chip">Par ${c.total_par}</span>
        <span class="course-chip">${c.total_holes} Holes</span>
        ${c.established_year ? `<span class="course-chip">Est. ${c.established_year}</span>` : ""}
      </div>
    `;
    card.querySelector(".course-card-loc").textContent = c.city || c.location || "";
    card.querySelector("h3").textContent = c.name;
    card.querySelector(".course-card-desc").textContent = c.description || "";
    card.addEventListener("click", () => selectCourse(idx, true));
    el.courseViewport.appendChild(card);

    const pill = document.createElement("button");
    pill.type = "button";
    pill.className = "course-pill";
    pill.textContent = (c.slug || c.name).toUpperCase().slice(0, 10);
    pill.title = c.name;
    pill.addEventListener("click", () => selectCourse(idx, true));
    el.courseQuickPills.appendChild(pill);
  });
}

async function selectCourse(index, smoothScroll = true) {
  const list = getFilteredCourses();
  if (!list.length) return;
  const max = list.length - 1;
  const clamped = Math.max(0, Math.min(max, index));
  state.courseIndex = clamped;
  el.courseCounter.textContent = `${clamped + 1} / ${list.length}`;
  el.coursePrevBtn.disabled = clamped === 0;
  el.courseNextBtn.disabled = clamped === max;

  const cards = el.courseViewport.querySelectorAll(".course-slide-card");
  cards.forEach((c, i) => c.classList.toggle("is-selected", i === clamped));

  const pills = el.courseQuickPills.querySelectorAll(".course-pill");
  pills.forEach((p, i) => p.classList.toggle("is-selected", i === clamped));

  if (smoothScroll && cards[clamped]) {
    cards[clamped].scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
  }
  if (pills[clamped]) {
    pills[clamped].scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
  }

  try {
    state.activeCourseDetails = await getCourseDetails(list[clamped].id);
    renderTeeCards(state.activeCourseDetails.tees || []);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderTeeCards(tees) {
  el.teeCardsGrid.innerHTML = "";
  const list = tees.length
    ? tees
    : [{ id: null, name: "White", label: "White Tee", color: "#e5e7eb", total_yardage: 6300, course_rating: 70.8, slope_rating: 128 }];

  const defaultTee = list.find((t) => String(t.name).toLowerCase() === "white") || list[0];
  state.selectedTee = defaultTee;

  list.forEach((t) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `tee-card ${t.name === defaultTee.name ? "is-selected" : ""}`;
    btn.innerHTML = `
      <span class="tee-swatch" style="background:${t.color || "#cbd5e1"};"></span>
      <span class="tee-info"><strong></strong><small></small></span>
    `;
    btn.querySelector("strong").textContent = t.name;
    btn.querySelector("small").textContent = `${t.total_yardage ? Number(t.total_yardage).toLocaleString() + " yds" : "—"} • ${t.course_rating ?? "—"}/${t.slope_rating ?? "—"}`;
    btn.addEventListener("click", () => {
      state.selectedTee = t;
      el.teeCardsGrid.querySelectorAll(".tee-card").forEach((c) => c.classList.toggle("is-selected", c === btn));
      updateSetupSummary();
    });
    el.teeCardsGrid.appendChild(btn);
  });
  updateSetupSummary();
}

function normalizeHoleFormat(raw) {
  const s = String(raw ?? "18").trim().toLowerCase();
  if (s === "back_9" || s === "back9" || s === "back") return "back_9";
  if (s === "front_9" || s === "front9" || s === "front" || s === "9") return "front_9";
  return "18";
}

function formatHoleLabel(fmt) {
  const norm = normalizeHoleFormat(fmt);
  if (norm === "back_9") return "Back 9";
  if (norm === "front_9") return "Front 9";
  return "18H";
}

function updateSetupSummary() {
  const c = state.activeCourseDetails;
  const t = state.selectedTee;
  el.selectedTeeSummary.textContent = t
    ? `${t.name} • ${t.total_yardage ? Number(t.total_yardage).toLocaleString() + " yds" : "—"}`
    : "";
  el.setupSummaryLine.textContent = c && t ? `${c.name} • ${t.name} • ${formatHoleLabel(state.holeFormat)}` : "Select course & tee";
}

function buildHolesTemplate(holeFormat) {
  const fmt = normalizeHoleFormat(holeFormat);
  const courseHoles = state.activeCourseDetails?.holes || [];
  const courseHoleCount = Number(state.activeCourseDetails?.total_holes || courseHoles.length || 18);
  const startHole = fmt === "back_9" && courseHoleCount >= 18 ? 10 : 1;
  const endHole = fmt === "front_9" ? Math.min(9, courseHoleCount) : courseHoleCount;
  const selectedTeeId = state.selectedTee?.id ? Number(state.selectedTee.id) : null;
  const defaultPars = [4, 5, 3, 4, 4, 4, 5, 3, 4, 4, 3, 5, 4, 3, 4, 5, 4, 4];

  const holes = [];
  for (let i = startHole; i <= endHole; i++) {
    const ch = courseHoles.find((h) => Number(h.hole_number) === i);
    const par = ch?.par || defaultPars[(i - 1) % 18];
    let yardage = par === 3 ? 165 : par === 5 ? 520 : 385;
    if (ch?.course_hole_tees?.length) {
      const match = selectedTeeId
        ? ch.course_hole_tees.find((t) => Number(t.tee_id) === selectedTeeId)
        : null;
      yardage = match?.yardage || ch.course_hole_tees[0].yardage || yardage;
    }
    holes.push({
      hole_number: i,
      par,
      stroke_index: ch?.stroke_index ?? i,
      yardage,
      strokes: par,
      putts: 2,
      gir: true,
      fairway_hit: par > 3,
      penalty_strokes: 0,
      lost_balls: 0,
      water_hazard: false,
      out_of_bounds: false,
      chips: 0,
    });
  }
  return holes;
}

async function handleCreateDraftRound() {
  if (!state.activeCourseDetails || !state.selectedTee) return;
  el.btnCreateRound.disabled = true;
  el.btnCreateRound.textContent = "Starting…";
  try {
    const holeFormat = normalizeHoleFormat(state.holeFormat);
    const created = await createDraftRound({
      course_id: Number(state.activeCourseDetails.id),
      tee_key: state.selectedTee.name,
      tee_label: state.selectedTee.label || `${state.selectedTee.name} Tee`,
      played_at: el.playedAtInput.value,
      notes: el.notesInput.value.trim(),
    });

    state.activeRound = {
      ...created,
      holes_played_type: holeFormat,
      courses: created.courses || {
        name: state.activeCourseDetails.name,
        total_par: holeFormat === "18" ? state.activeCourseDetails.total_par || 72 : 36,
      },
    };
    state.holes = buildHolesTemplate(holeFormat);
    state.savedHoles = new Set();
    state.dirtyHoles = new Set();
    state.activeHoleNumber = holeFormat === "back_9" ? 10 : 1;
    state.activeAnalysis = null;
    state.summaryOpen = false;
    el.fullScorecardDrawer.classList.add("hidden");
    el.btnToggleSummary.setAttribute("aria-expanded", "false");
    el.btnToggleSummary.textContent = "Show Full Scorecard Summary ▾";

    openScoringWorkspace();
    persistLocalDraft();
    updateHoleSaveStatusForActive();
    switchView("scorecard");
    showToast(`Round #${state.activeRound.id} started`, "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    el.btnCreateRound.disabled = false;
    el.btnCreateRound.textContent = "Start Round →";
  }
}

// ── Hole Scorecard ──────────────────────────────────────────────────────────
function openScoringWorkspace() {
  if (!state.activeRound) return;
  el.scorecardEmpty.classList.add("hidden");
  el.scoringWorkspace.classList.remove("hidden");
  const courseName = state.activeRound.courses?.name || "Golf Course";
  const teeLabel = state.activeRound.tee_key || "";
  el.scorecardRoundTitle.textContent = courseName;
  el.scorecardRoundSubtitle.textContent = [`#${state.activeRound.id}`, state.activeRound.played_at, teeLabel, `${state.holes.length}H`].filter(Boolean).join(" • ");
  selectHole(state.activeHoleNumber, null);
}

function getActiveHole() {
  return state.holes.find((h) => Number(h.hole_number) === Number(state.activeHoleNumber));
}

function scoreLabelFor(strokes, par) {
  const diff = strokes - par;
  if (strokes === 1) return { text: "Ace", cls: "badge-normal" };
  if (diff <= -2) return { text: `Eagle ${diff}`, cls: "badge-normal" };
  if (diff === -1) return { text: "Birdie -1", cls: "badge-normal" };
  if (diff === 0) return { text: "Par E", cls: "badge-neutral" };
  if (diff === 1) return { text: "Bogey +1", cls: "badge-medium" };
  return { text: `+${diff}`, cls: "badge-high" };
}

function selectHole(holeNumber, direction = "next") {
  if (!state.holes.length) return;
  const minHole = Number(state.holes[0].hole_number);
  const maxHole = Number(state.holes[state.holes.length - 1].hole_number);
  const target = Math.max(minHole, Math.min(maxHole, Number(holeNumber)));
  if (target === state.activeHoleNumber && direction !== null) return;
  state.activeHoleNumber = target;
  persistLocalDraft();
  updateHoleEditorDisplay();
  refreshLiveTotalsAndGrid();

  const activePill = el.holePillsStrip.querySelector(".hole-pill.is-active");
  if (activePill) activePill.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });

  if (direction === "next") retriggerAnimation(el.holeEditorCard, "swipe-in-right");
  else if (direction === "prev") retriggerAnimation(el.holeEditorCard, "swipe-in-left");
}

function updateHoleEditorDisplay() {
  const hole = getActiveHole();
  if (!hole) return;
  const firstHoleNum = Number(state.holes[0]?.hole_number ?? 1);
  if (el.editorSwipeHint) {
    el.editorSwipeHint.classList.toggle("hidden", Number(hole.hole_number) !== firstHoleNum);
  }
  const siText = hole.stroke_index ?? "—";
  el.editorHoleHeading.textContent = `Hole ${hole.hole_number}`;
  el.editorHoleMeta.textContent = `Par ${hole.par} • ${hole.yardage ?? "—"} yds • SI ${siText}`;
  if (el.holeParDisplay) el.holeParDisplay.textContent = String(hole.par);
  if (el.holeYardageDisplay) el.holeYardageDisplay.textContent = String(hole.yardage ?? "—");
  if (el.holeSiDisplay) el.holeSiDisplay.textContent = String(siText);

  const chip = scoreLabelFor(Number(hole.strokes), Number(hole.par));
  el.editorScoreChip.textContent = chip.text;
  el.editorScoreChip.className = `badge ${chip.cls}`;
  el.editorThreePuttFlag.classList.toggle("hidden", Number(hole.putts) < 3);

  el.valStrokes.textContent = String(hole.strokes);
  el.valPutts.textContent = String(hole.putts);
  el.valPenalties.textContent = String(hole.penalty_strokes || 0);

  const isPar3 = Number(hole.par) === 3;
  setTapToggle(el.toggleGir, Boolean(hole.gir), false);
  setTapToggle(el.toggleFairway, !isPar3 && Boolean(hole.fairway_hit), isPar3);
  el.fairwayToggleLabel.textContent = isPar3 ? "N/A Par 3" : "Fairway";
  setTapToggle(el.toggleWater, Boolean(hole.water_hazard), false);
  setTapToggle(el.toggleOb, Boolean(hole.out_of_bounds), false);

  const minHole = Number(state.holes[0]?.hole_number ?? 1);
  const maxHole = Number(state.holes[state.holes.length - 1]?.hole_number ?? state.holes.length);
  el.btnPrevHole.disabled = hole.hole_number <= minHole;
  el.btnNextHole.disabled = hole.hole_number >= maxHole;
  const isFinalHole = hole.hole_number >= maxHole;
  el.btnSaveHole.textContent = isFinalHole ? "Save Final Hole ✓" : "Save & Next Hole →";
  updateHoleSaveStatusForActive();

  // Show flashy Analyze button ONLY on final hole (Hole 18 for 18H, Hole 9 for 9H)
  const wasHidden = el.btnRunAnalysis.classList.contains("hidden");
  el.btnRunAnalysis.classList.toggle("hidden", !isFinalHole);
  if (isFinalHole && wasHidden) {
    retriggerAnimation(el.btnRunAnalysis, "view-enter");
  }
}

function setTapToggle(btn, isOn, isDisabled) {
  btn.classList.toggle("is-on", isOn);
  btn.classList.toggle("is-disabled", isDisabled);
  btn.disabled = isDisabled;
  btn.setAttribute("aria-pressed", String(isOn));
}

function refreshLiveTotalsAndGrid() {
  const stats = calculateLiveStats(state.holes);
  el.statTotalStrokes.textContent = String(stats.totalStrokes);
  el.statTotalPar.textContent = String(stats.totalPar);
  el.statScoreToPar.textContent = stats.scoreToParText;
  el.statFairwayPct.textContent = stats.fairwayPct;
  el.statThreePuttRate.textContent = stats.threePuttRate;

  renderHolePills(el.holePillsStrip, state.holes, state.activeHoleNumber, (holeNum) => {
    selectHole(holeNum, holeNum >= state.activeHoleNumber ? "next" : "prev");
  }, state.savedHoles);
  renderScorecardTable(el.scorecardTbody, state.holes, state.activeHoleNumber, (holeNum) => {
    selectHole(holeNum, holeNum >= state.activeHoleNumber ? "next" : "prev");
  });
}

async function handleSaveHole() {
  if (!state.activeRound) return;
  const hole = getActiveHole();
  if (!hole) return;
  el.btnSaveHole.disabled = true;
  setSaveStatus("Saving…", "saving");
  try {
    await upsertHoleScore(state.activeRound.id, hole.hole_number, hole);
    if (state.dirtyHoles) state.dirtyHoles.delete(Number(hole.hole_number));
    if (!state.savedHoles) state.savedHoles = new Set();
    state.savedHoles.add(Number(hole.hole_number));
    persistLocalDraft();
    updateHoleSaveStatusForActive();
    refreshLiveTotalsAndGrid();
    const maxHoleNum = Number(state.holes[state.holes.length - 1]?.hole_number ?? state.holes.length);
    if (hole.hole_number < maxHoleNum) {
      selectHole(hole.hole_number + 1, "next");
    } else {
      showToast("All holes saved — ready for AI Debrief", "success");
      el.btnRunAnalysis.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  } catch {
    if (!state.dirtyHoles) state.dirtyHoles = new Set();
    state.dirtyHoles.add(Number(hole.hole_number));
    persistLocalDraft();
    setSaveStatus("Saved offline", "offline");
    showToast("Saved offline — will sync automatically", "info");
  } finally {
    el.btnSaveHole.disabled = false;
  }
}

// ── Saved Rounds & Read-Only Round Viewer ───────────────────────────────────
function renderCurrentRoundsList() {
  renderSavedRoundsList(
    el.savedRoundsList,
    state.lastRoundsList || [],
    {
      onViewRound: (roundId) => openRoundViewer(roundId),
      onOpenWizard: (roundId) => loadExistingRound(roundId, "scorecard"),
      onOpenDebrief: (roundId) => loadExistingRound(roundId, "debrief"),
      onDeleteRound: async (roundId, courseName = "") => {
        const label = courseName ? `Round #${roundId} (${courseName})` : `Round #${roundId}`;
        if (!window.confirm(`Delete ${label}?`)) return;
        if (!window.confirm(`Confirm again: permanently delete ${label} and all of its hole scores and AI analysis? This cannot be undone.`)) return;
        try {
          await deleteRound(roundId);
          clearLocalDraft(roundId);
          if (state.activeRound?.id === roundId) {
            state.activeRound = null;
            state.holes = [];
            state.activeAnalysis = null;
            el.scoringWorkspace.classList.add("hidden");
            el.scorecardEmpty.classList.remove("hidden");
          }
          showToast(`Deleted Round #${roundId}`, "info");
          await loadSavedRounds();
        } catch (err) {
          showToast(err.message, "error");
        }
      },
    },
    state.roundsSort || "in_progress"
  );
}

async function loadSavedRounds() {
  if (!state.user) return;
  try {
    const rounds = await getRounds();
    state.lastRoundsList = rounds;
    renderResumeRoundBanner(rounds);
    renderCurrentRoundsList();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function setViewerTab(tab) {
  const isScore = tab === "scorecard";
  el.viewerTabScorecard.classList.toggle("active", isScore);
  el.viewerTabScorecard.setAttribute("aria-selected", String(isScore));
  el.viewerTabAnalysis.classList.toggle("active", !isScore);
  el.viewerTabAnalysis.setAttribute("aria-selected", String(!isScore));
  el.viewerPanelScorecard.classList.toggle("hidden", !isScore);
  el.viewerPanelAnalysis.classList.toggle("hidden", isScore);
}

function closeRoundViewer() {
  el.roundViewerModal.classList.add("hidden");
  document.body.style.overflow = "";
}

async function openRoundViewer(roundId) {
  try {
    const round = await getRoundDetails(roundId);
    state.viewerRoundId = round.id;
    const scores = round.scores || [];
    const analysis = round.round_analyses?.[0] || null;
    const stats = calculateLiveStats(scores);

    el.viewerSubtitle.textContent = [`#${round.id}`, round.played_at, round.tee_key, `${scores.length}H`].filter(Boolean).join(" • ");
    el.viewerTitle.textContent = round.courses?.name || "Golf Course";
    el.viewerStats.innerHTML = `
      <div class="stat-pill"><span class="stat-label">Strokes</span><strong>${stats.totalStrokes}</strong></div>
      <div class="stat-pill"><span class="stat-label">Par</span><strong>${stats.totalPar}</strong></div>
      <div class="stat-pill"><span class="stat-label">To Par</span><strong>${stats.scoreToParText}</strong></div>
      <div class="stat-pill"><span class="stat-label">FIR %</span><strong>${stats.fairwayPct}</strong></div>
      <div class="stat-pill"><span class="stat-label">3-Putt</span><strong>${stats.threePuttRate}</strong></div>
    `;
    if (el.viewerNotes) {
      const notesText = String(round.notes || "").trim();
      el.viewerNotes.textContent = notesText ? `Note: ${notesText}` : "";
      el.viewerNotes.classList.toggle("hidden", !notesText);
    }

    renderScorecardTable(el.viewerScorecardTbody, scores, -1, () => { });
    renderReadOnlyAnalysisSummary(el.viewerPanelAnalysis, analysis);
    el.btnViewerDebrief.textContent = analysis ? "Open Debrief" : "Analyze Round";

    setViewerTab("scorecard");
    el.roundViewerModal.classList.remove("hidden");
    document.body.style.overflow = "hidden";
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadExistingRound(roundId, targetView) {
  try {
    const round = await getRoundDetails(roundId);
    if (round.course_id) state.activeCourseDetails = await getCourseDetails(round.course_id);
    const courseHoles = state.activeCourseDetails?.holes || [];
    const matchedTee = (state.activeCourseDetails?.tees || []).find(
      (t) => t.name.toLowerCase() === String(round.tee_key || "").toLowerCase()
    );
    state.selectedTee = matchedTee || state.selectedTee;
    state.activeRound = round;
    const rawScores = round.scores || [];
    const maxHole = rawScores.reduce((m, s) => Math.max(m, Number(s.hole_number) || 0), 0);
    const minHole = rawScores.length ? rawScores.reduce((m, s) => Math.min(m, Number(s.hole_number) || 18), 18) : 1;
    let inferred = normalizeHoleFormat(round.holes_played_type);
    if (rawScores.length === 9 && minHole >= 10) inferred = "back_9";
    else if (rawScores.length === 9 && maxHole <= 9) inferred = "front_9";
    state.holeFormat = inferred;
    state.holes = mergeScoresWithTemplate(state.holeFormat, rawScores, courseHoles, matchedTee);
    state.savedHoles = new Set(rawScores.map((s) => Number(s.hole_number)));
    state.dirtyHoles = new Set();

    // Jump directly to first unsaved hole when resuming an incomplete round
    const firstUnsaved = state.holes.find((h) => !state.savedHoles.has(Number(h.hole_number)));
    state.activeHoleNumber = firstUnsaved && targetView !== "debrief"
      ? Number(firstUnsaved.hole_number)
      : Number(state.holes[0]?.hole_number ?? 1);
    state.summaryOpen = false;
    el.fullScorecardDrawer.classList.add("hidden");
    el.btnToggleSummary.textContent = "Show Full Scorecard Summary ▾";
    openScoringWorkspace();

    if (targetView === "debrief") {
      if (round.round_analyses?.length) {
        state.activeAnalysis = round.round_analyses[0];
        showDebriefView();
      } else {
        await handleRunAnalysis();
      }
    } else {
      switchView("scorecard");
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ── Debrief Deck & PGA Coach Chat ───────────────────────────────────────────
function setAnalyzeButtonBusy(busy) {
  [el.btnRunAnalysis, el.btnReanalyze].forEach((btn) => {
    if (!btn) return;
    btn.disabled = busy;
    btn.classList.toggle("is-analyzing", busy);
    const label = btn.querySelector(".btn-debrief-text");
    const icon = btn.querySelector(".btn-debrief-icon");
    if (label) {
      label.textContent = btn === el.btnRunAnalysis
        ? busy ? "Analyzing…" : "Analyze My Round"
        : busy ? "…" : "Re-run";
    }
    if (icon) icon.textContent = busy ? "◌" : (btn === el.btnRunAnalysis ? "✨" : "⚡");
  });
}

function goToDebriefSlide(index) {
  const clamped = Math.max(0, Math.min(3, index));
  state.debriefSlideIndex = clamped;
  el.debriefDeckTrack.style.transform = `translateX(-${clamped * 100}%)`;
  el.debriefPrevBtn.disabled = clamped === 0;
  el.debriefNextBtn.disabled = clamped === 3;
  el.debriefDeckTabs.forEach((t) => t.classList.toggle("active", Number(t.dataset.slide) === clamped));
  el.debriefDeckDots.forEach((d) => d.classList.toggle("is-active", Number(d.dataset.slide) === clamped));
}

async function handleRunAnalysis() {
  if (!state.activeRound) return;
  setAnalyzeButtonBusy(true);
  try {
    if (!state.savedHoles) state.savedHoles = new Set();
    for (const h of state.holes) {
      await upsertHoleScore(state.activeRound.id, h.hole_number, h);
      state.savedHoles.add(Number(h.hole_number));
    }
    const analysis = await analyzeRound(state.activeRound.id);
    state.activeAnalysis = analysis;
    clearLocalDraft(state.activeRound.id);
    showDebriefView();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setAnalyzeButtonBusy(false);
  }
}

function showDebriefView() {
  if (!state.activeRound || !state.activeAnalysis) return;
  el.debriefEmpty.classList.add("hidden");
  el.debriefContent.classList.remove("hidden");

  renderDebriefAnalysis(
    {
      roundTitle: el.roundTitle,
      roundSubtitle: el.roundSubtitle,
      overallRiskBadge: el.overallRiskBadge,
      drivingRiskBadge: el.drivingRiskBadge,
      drivingRiskText: el.drivingRiskText,
      drivingMetrics: el.drivingMetrics,
      puttingRiskBadge: el.puttingRiskBadge,
      puttingRiskText: el.puttingRiskText,
      puttingMetrics: el.puttingMetrics,
      scoringRiskBadge: el.scoringRiskBadge,
      scoringRiskText: el.scoringRiskText,
      scoringMetrics: el.scoringMetrics,
      diagnosticPanel: el.debriefDiagnosticPanel,
      planPanel: el.debriefPlanPanel,
    },
    state.activeRound,
    state.activeAnalysis
  );

  const rid = state.activeRound.id;
  el.chatRoundScope.textContent = `${state.activeRound.courses?.name || "Course"} • #${rid}`;
  renderChatMessages(el.chatMessages, state.chatByRoundId[rid] || []);
  goToDebriefSlide(0);
  switchView("debrief");
}

async function handleSendChat(userText) {
  if (!state.activeRound) return;
  const rid = state.activeRound.id;
  const history = state.chatByRoundId[rid] || [];
  const updated = [...history, { role: "user", content: userText }];
  state.chatByRoundId[rid] = updated;
  renderChatMessages(el.chatMessages, updated);

  el.btnChatSend.disabled = true;
  try {
    const res = await sendCoachMessage(rid, userText, history);
    state.chatByRoundId[rid] = [...updated, { role: "assistant", content: res.reply || "No reply returned." }];
    renderChatMessages(el.chatMessages, state.chatByRoundId[rid]);
  } catch (err) {
    state.chatByRoundId[rid] = [...updated, { role: "assistant", content: `Coach unavailable (${err.message}).` }];
    renderChatMessages(el.chatMessages, state.chatByRoundId[rid]);
  } finally {
    el.btnChatSend.disabled = false;
  }
}
