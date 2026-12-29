/**
 * Pure UI Rendering Components (DOM-only, zero API/fetch calls)
 * ---------------------------------------------------------------------------
 * Keeping rendering separated from `apiClient.js` ensures switching
 * `USE_MOCK = false` requires zero UI rewrites.
 */

function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = value == null ? "" : String(value);
  return div.innerHTML;
}

export function formatScoreToPar(diff) {
  if (diff > 0) return `+${diff}`;
  if (diff === 0) return "E";
  return `${diff}`;
}

export function riskBadgeClass(riskText) {
  const txt = String(riskText || "").toLowerCase();
  if (txt.includes("high")) return "badge-high";
  if (txt.includes("medium") || txt.includes("moderate")) return "badge-medium";
  if (txt.includes("low") || txt.includes("normal")) return "badge-low";
  return "badge-neutral";
}

export function extractRiskLabel(riskText) {
  const txt = String(riskText || "").toLowerCase();
  if (txt.includes("high")) return "High Risk";
  if (txt.includes("medium") || txt.includes("moderate")) return "Medium Risk";
  if (txt.includes("very low")) return "Very Low Risk";
  if (txt.includes("low")) return "Low Risk";
  return "Normal";
}

/**
 * Compute live scorecard summary metrics across the active hole list.
 */
export function calculateLiveStats(holes) {
  const totalStrokes = holes.reduce((sum, h) => sum + Number(h.strokes || 0), 0);
  const totalPar = holes.reduce((sum, h) => sum + Number(h.par || 4), 0);
  const scoreToPar = totalStrokes - totalPar;

  const fairwayHoles = holes.filter((h) => Number(h.par) > 3);
  const fairwaysHit = fairwayHoles.filter((h) => Boolean(h.fairway_hit)).length;
  const fairwayPct = fairwayHoles.length
    ? Math.round((fairwaysHit / fairwayHoles.length) * 100)
    : 0;

  const threePutts = holes.filter((h) => Number(h.putts || 0) >= 3).length;
  const threePuttRate = holes.length ? Math.round((threePutts / holes.length) * 100) : 0;

  return {
    totalStrokes,
    totalPar,
    scoreToParText: formatScoreToPar(scoreToPar),
    fairwayPct: `${fairwayPct}%`,
    threePuttRate: `${threePuttRate}%`,
  };
}

/**
 * Render clickable 9-hole or 18-hole scorecard table rows.
 */
export function renderScorecardTable(tbody, holes, activeHoleNumber, onSelectHole) {
  tbody.innerHTML = "";

  holes.forEach((hole) => {
    const tr = document.createElement("tr");
    const isThreePutt = Number(hole.putts) >= 3;
    const isActive = Number(hole.hole_number) === Number(activeHoleNumber);
    tr.className = "scorecard-row";
    if (isActive) tr.classList.add("is-active");
    if (isThreePutt) tr.classList.add("is-three-putt");

    const hazards = [];
    if (hole.water_hazard) hazards.push("Water");
    if (hole.out_of_bounds) hazards.push("OB");
    const hazardText = hazards.length ? hazards.join(", ") : "—";

    const firDisplay = Number(hole.par) === 3 ? "N/A" : hole.fairway_hit ? "Yes" : "No";
    const girDisplay = hole.gir ? "Yes" : "No";

    tr.innerHTML = `
      <td><strong>#${escapeHtml(hole.hole_number)}</strong></td>
      <td>${escapeHtml(hole.par)}</td>
      <td>${escapeHtml(hole.yardage ?? "—")}</td>
      <td><strong>${escapeHtml(hole.strokes)}</strong></td>
      <td>
        <span class="putt-pill ${isThreePutt ? "three-putt" : ""}">
          ${escapeHtml(hole.putts)}${isThreePutt ? " (3P)" : ""}
        </span>
      </td>
      <td>${girDisplay}</td>
      <td>${firDisplay}</td>
      <td>${escapeHtml(hole.penalty_strokes || 0)}</td>
      <td>${escapeHtml(hazardText)}</td>
    `;

    tr.addEventListener("click", () => onSelectHole(hole.hole_number));
    tbody.appendChild(tr);
  });
}

/**
 * Render clickable hole stepper pills above the hole editor & scorecard.
 * Saved holes turn green; traditional USGA/R&A score symbols mark saved scores:
 *   - Eagle or better (≤ -2): double circle
 *   - Birdie (-1): single circle
 *   - Par (0): plain number
 *   - Bogey (+1): single square
 *   - Double bogey or worse (≥ +2): double square
 */
export function renderHolePills(container, holes, activeHoleNumber, onSelectHole, savedHoles = null) {
  container.innerHTML = "";
  const savedSet = savedHoles instanceof Set ? savedHoles : null;

  holes.forEach((hole) => {
    const btn = document.createElement("button");
    btn.type = "button";
    const holeNum = Number(hole.hole_number);
    const strokes = Number(hole.strokes);
    const par = Number(hole.par);
    const diff = strokes - par;
    const isSaved = savedSet ? savedSet.has(holeNum) : true;

    btn.className = "hole-pill";
    if (isSaved) btn.classList.add("is-saved");
    if (holeNum === Number(activeHoleNumber)) btn.classList.add("is-active");
    if (isSaved && Number(hole.putts) >= 3) btn.classList.add("is-three-putt");

    let scoreCls = "hole-pill-score";
    if (isSaved) {
      if (diff <= -2) scoreCls += " score-mark is-eagle";
      else if (diff === -1) scoreCls += " score-mark is-birdie";
      else if (diff === 1) scoreCls += " score-mark is-bogey";
      else if (diff >= 2) scoreCls += " score-mark is-double-bogey";
    }

    btn.innerHTML = `
      <span class="hole-pill-num">${escapeHtml(hole.hole_number)}</span>
      <span class="${scoreCls}">${escapeHtml(hole.strokes)}</span>
    `;
    const statusLabel = isSaved ? "Saved" : "Not saved";
    btn.title = `Hole ${hole.hole_number} — Par ${hole.par}, ${hole.strokes} strokes (${statusLabel})`;
    btn.addEventListener("click", () => onSelectHole(hole.hole_number));
    container.appendChild(btn);
  });
}

/**
 * Render saved rounds list view with Read-Only View, Edit, Debrief, and Delete.
 */
export function renderSavedRoundsList(container, rounds, { onViewRound, onOpenWizard, onOpenDebrief, onDeleteRound }, sortBy = "in_progress") {
  container.innerHTML = "";

  if (!rounds || rounds.length === 0) {
    container.innerHTML = `
      <p class="ios-sublabel">No saved rounds in your account yet. Start your first round to begin tracking!</p>
    `;
    return;
  }

  const scoreVal = (r) => (r.total_strokes != null ? Number(r.total_strokes) : null);
  const dateVal = (r) => String(r.played_at || "");
  const nameVal = (r) => String(r.courses?.name || "").toLowerCase();

  const sorted = [...rounds].sort((a, b) => {
    if (sortBy === "date_desc") {
      return dateVal(b).localeCompare(dateVal(a)) || Number(b.id) - Number(a.id);
    }
    if (sortBy === "date_asc") {
      return dateVal(a).localeCompare(dateVal(b)) || Number(a.id) - Number(b.id);
    }
    if (sortBy === "score_asc") {
      const sa = scoreVal(a), sb = scoreVal(b);
      if (sa === null && sb === null) return Number(b.id) - Number(a.id);
      if (sa === null) return 1;
      if (sb === null) return -1;
      return sa - sb || dateVal(b).localeCompare(dateVal(a));
    }
    if (sortBy === "score_desc") {
      const sa = scoreVal(a), sb = scoreVal(b);
      if (sa === null && sb === null) return Number(b.id) - Number(a.id);
      if (sa === null) return 1;
      if (sb === null) return -1;
      return sb - sa || dateVal(b).localeCompare(dateVal(a));
    }
    if (sortBy === "course_asc") {
      return nameVal(a).localeCompare(nameVal(b)) || dateVal(b).localeCompare(dateVal(a));
    }
    // Default: in_progress first, then newest round id
    const aOpen = a.analysis_status !== "analyzed" ? 0 : 1;
    const bOpen = b.analysis_status !== "analyzed" ? 0 : 1;
    if (aOpen !== bOpen) return aOpen - bOpen;
    return dateVal(b).localeCompare(dateVal(a)) || Number(b.id) - Number(a.id);
  });

  sorted.forEach((round) => {
    const card = document.createElement("div");
    const analysisStatus = round.analysis_status || "pending";
    const isInProgress = analysisStatus !== "analyzed";
    card.className = isInProgress ? "round-row-card is-in-progress" : "round-row-card";

    const courseName = round.courses?.name || `Course #${round.course_id || 1}`;
    const scoreSummary =
      round.total_strokes != null
        ? `${round.total_strokes} (${round.score_diff || "E"})`
        : "No holes yet";
    const badgeCls =
      analysisStatus === "analyzed"
        ? "badge-normal"
        : analysisStatus === "failed"
        ? "badge-high"
        : "badge-medium";
    const badgeText = isInProgress ? "IN PROGRESS" : "ANALYZED";

    const topRow = document.createElement("div");
    topRow.className = "round-row-top";

    const notesText = String(round.notes || "").trim();
    const infoDiv = document.createElement("div");
    infoDiv.innerHTML = `
      <div class="round-row-title">${escapeHtml(courseName)}</div>
      <div class="round-row-meta">
        #${escapeHtml(round.id)} • ${escapeHtml(round.played_at || "")} • ${escapeHtml(round.tee_key || "White")} • <strong>${escapeHtml(scoreSummary)}</strong>
      </div>
      ${notesText ? `<div class="round-row-notes">${escapeHtml(notesText)}</div>` : ""}
    `;

    const statusBadge = document.createElement("span");
    statusBadge.className = `badge ${badgeCls}`;
    statusBadge.textContent = badgeText;
    topRow.append(infoDiv, statusBadge);

    const actionsDiv = document.createElement("div");
    actionsDiv.className = "round-row-actions";

    if (typeof onViewRound === "function") {
      const btnView = document.createElement("button");
      btnView.type = "button";
      btnView.className = "btn btn-primary btn-sm btn-pill";
      btnView.textContent = "View";
      btnView.addEventListener("click", () => onViewRound(round.id));
      actionsDiv.appendChild(btnView);
    }

    const btnWizard = document.createElement("button");
    btnWizard.type = "button";
    btnWizard.className = "btn btn-secondary btn-sm btn-pill";
    btnWizard.textContent = "Edit";
    btnWizard.addEventListener("click", () => onOpenWizard(round.id));

    const btnDebrief = document.createElement("button");
    btnDebrief.type = "button";
    btnDebrief.className = "btn btn-secondary btn-sm btn-pill";
    btnDebrief.textContent = analysisStatus === "analyzed" ? "Debrief" : "Analyze";
    btnDebrief.addEventListener("click", () => onOpenDebrief(round.id));

    actionsDiv.append(btnWizard, btnDebrief);

    if (typeof onDeleteRound === "function") {
      const btnDelete = document.createElement("button");
      btnDelete.type = "button";
      btnDelete.className = "btn btn-danger-ghost btn-sm btn-pill";
      btnDelete.textContent = "Delete";
      btnDelete.addEventListener("click", () => onDeleteRound(round.id, courseName));
      actionsDiv.appendChild(btnDelete);
    }

    card.append(topRow, actionsDiv);
    container.appendChild(card);
  });
}

/**
 * Populate read-only Scorecard + Analysis summary inside the Round Viewer modal.
 */
export function renderReadOnlyAnalysisSummary(container, analysis) {
  container.innerHTML = "";
  if (!analysis) {
    container.innerHTML = `<p class="ios-sublabel" style="text-align:center; padding: 20px 0;">This round hasn't been analyzed yet. Tap <strong>Open Debrief</strong> to run AI analysis.</p>`;
    return;
  }

  const drv = analysis.driving_analysis || {};
  const put = analysis.putting_analysis || {};
  const sco = analysis.scoring_analysis || {};
  const risk = analysis.risk_analysis || {};
  const overall = risk.overall_risk || "Normal";
  const isHigh = overall.toLowerCase() === "high";

  let detailHtml = "";
  if (isHigh && analysis.detailed_analysis) {
    const det = analysis.detailed_analysis;
    const model = det.recommendation || {};
    const rec = model.recommendation || {};
    const items = Array.isArray(rec.action_items) ? rec.action_items : [];
    detailHtml = `
      <div class="analysis-block callout-box callout-high">
        <strong>Priority: ${escapeHtml(det.priority_area || model.priority_area || "Scoring")}</strong>
        <p style="margin:6px 0 0;">${escapeHtml(det.reason || model.reason || "")}</p>
      </div>
      ${model.analysis ? `<div class="analysis-block"><h4>Diagnostic</h4><p style="font-size:0.88rem; margin:0;">${escapeHtml(model.analysis)}</p></div>` : ""}
      ${items.length ? `<div class="analysis-block"><h4>Action Items</h4><ol class="analysis-list action-checklist">${items.map((i) => `<li>${escapeHtml(i)}</li>`).join("")}</ol></div>` : ""}
    `;
  } else {
    const ovr = analysis.overall_analysis || {};
    const ans = ovr.answer || ovr;
    const strengths = Array.isArray(ans.strengths) ? ans.strengths : [];
    detailHtml = `
      <div class="analysis-block callout-box">
        <strong>Summary</strong>
        <p style="margin:6px 0 0;">${escapeHtml(ans.summary || "Solid round completed.")}</p>
      </div>
      ${strengths.length ? `<div class="analysis-block"><h4>Strengths</h4><ul class="analysis-list">${strengths.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul></div>` : ""}
      ${ans.next_step ? `<div class="analysis-block"><h4>Next Step</h4><p style="font-size:0.88rem; margin:0;">${escapeHtml(ans.next_step)}</p></div>` : ""}
    `;
  }

  container.innerHTML = `
    <div class="viewer-risk-row">
      <span class="badge ${isHigh ? "badge-high" : "badge-normal"}">${escapeHtml(overall)} Risk</span>
      <span class="ios-sublabel">FIR ${escapeHtml(drv.fairway_percentage ?? 0)}% • ${escapeHtml(put.total_putts ?? 0)} putts • ${escapeHtml(put.three_putts ?? 0)} three-putts • ${escapeHtml(sco.double_bogeys_or_worse ?? 0)} Dbl+</span>
    </div>
    ${detailHtml}
  `;
}

function renderMetricPairs(dlEl, pairs) {
  dlEl.innerHTML = "";
  pairs.forEach(([label, value]) => {
    const box = document.createElement("div");
    box.className = "metric-pair";
    box.innerHTML = `<dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd>`;
    dlEl.appendChild(box);
  });
}

/**
 * Render Driving / Putting / Scoring risk cards + conditional LangGraph debrief:
 *   - Normal Risk -> `overall_analysis`
 *   - High Risk   -> `detailed_analysis`
 */
export function renderDebriefAnalysis(els, roundMeta, analysis) {
  const courseName = roundMeta?.courses?.name || roundMeta?.courseName || "Golf Course";
  const playedAt = roundMeta?.played_at || "";
  const rawTee = roundMeta?.tee_key || String(roundMeta?.tee_label || "").replace(/^[^\w]+/, "").split(" (")[0];
  const shortId = roundMeta?.id || analysis?.round_id;

  els.roundTitle.textContent = courseName;
  els.roundSubtitle.textContent = [shortId ? `#${shortId}` : null, playedAt, rawTee].filter(Boolean).join(" • ");

  const drv = analysis.driving_analysis || {};
  const put = analysis.putting_analysis || {};
  const sco = analysis.scoring_analysis || {};
  const risk = analysis.risk_analysis || {};

  const overallRisk = risk.overall_risk || "Normal";
  const isHighRisk = overallRisk.toLowerCase() === "high";

  els.overallRiskBadge.textContent = `${overallRisk} Risk`;
  els.overallRiskBadge.className = `badge ${isHighRisk ? "badge-high" : "badge-normal"}`;

  // Driving pillar
  els.drivingRiskBadge.textContent = extractRiskLabel(risk.driving_risk);
  els.drivingRiskBadge.className = `badge ${riskBadgeClass(risk.driving_risk)}`;
  els.drivingRiskText.textContent = risk.driving_risk || "—";
  renderMetricPairs(els.drivingMetrics, [
    ["Fairways Hit", `${drv.fairway_hit ?? 0} / ${drv.total_fairway ?? 0}`],
    ["Fairway %", `${drv.fairway_percentage ?? 0}%`],
    ["Penalties", `${drv.penalty_strokes ?? 0}`],
    ["Water / OB", `${drv.water_hazards ?? 0} / ${drv.out_of_bounds ?? 0}`],
  ]);

  // Putting pillar
  els.puttingRiskBadge.textContent = extractRiskLabel(risk.putting_risk);
  els.puttingRiskBadge.className = `badge ${riskBadgeClass(risk.putting_risk)}`;
  els.puttingRiskText.textContent = risk.putting_risk || "—";
  renderMetricPairs(els.puttingMetrics, [
    ["Total Putts", `${put.total_putts ?? 0}`],
    ["Putts / Hole", `${put.average_putts_per_hole ?? 0}`],
    ["Three-Putts", `${put.three_putts ?? 0}`],
    ["3-Putt Rate", `${put.three_putt_rate ?? 0}%`],
  ]);

  // Scoring pillar
  const scoringRiskLines = Array.isArray(risk.scoring_risk) ? risk.scoring_risk : [];
  const combinedScoringRisk = scoringRiskLines.join(" ");
  els.scoringRiskBadge.textContent = extractRiskLabel(combinedScoringRisk);
  els.scoringRiskBadge.className = `badge ${riskBadgeClass(combinedScoringRisk)}`;
  els.scoringRiskText.textContent = scoringRiskLines.join(" | ") || "—";
  const diffSign = formatScoreToPar(Number(sco.score_to_par ?? 0));
  renderMetricPairs(els.scoringMetrics, [
    ["Score / Par", `${sco.total_strokes ?? 0} / ${sco.total_par ?? 0} (${diffSign})`],
    ["Birdies / Pars", `${sco.birdies ?? 0} / ${sco.pars ?? 0}`],
    ["Bogeys", `${sco.bogeys ?? 0}`],
    ["Double+", `${sco.double_bogeys_or_worse ?? 0}`],
  ]);

  // Split Debrief across two dedicated swipeable cards: Diagnostic + Practice Plan
  const diagPanel = els.diagnosticPanel;
  const planPanel = els.planPanel;
  if (diagPanel) diagPanel.innerHTML = "";
  if (planPanel) planPanel.innerHTML = "";

  if (isHighRisk && analysis.detailed_analysis) {
    const det = analysis.detailed_analysis;
    const model = det.recommendation || {};
    const rec = model.recommendation || {};
    const actionItems = Array.isArray(rec.action_items) ? rec.action_items : [];

    if (diagPanel) {
      diagPanel.innerHTML = `
        <div class="card-header-row">
          <div>
            <span class="slide-eyebrow">Card 2 of 4 • High-Risk Root Cause</span>
            <h3>Detailed Risk Diagnostic</h3>
          </div>
          <span class="badge badge-high">${escapeHtml(model.severity || "High")} Severity</span>
        </div>

        <div class="analysis-block callout-box callout-high">
          <strong>Priority Area: ${escapeHtml(det.priority_area || model.priority_area || "Scoring")}</strong>
          <p style="margin: 0.4rem 0 0;">${escapeHtml(det.reason || model.reason || "")}</p>
        </div>

        ${
          model.analysis
            ? `<div class="analysis-block">
                 <h4>Root-Cause Pattern</h4>
                 <p>${escapeHtml(model.analysis)}</p>
               </div>`
            : ""
        }
        ${rec.problem ? `<div class="analysis-block"><h4>Core Problem</h4><p>${escapeHtml(rec.problem)}</p></div>` : ""}
      `;
    }

    if (planPanel) {
      planPanel.innerHTML = `
        <div class="card-header-row">
          <div>
            <span class="slide-eyebrow">Card 3 of 4 • Next Session Drills</span>
            <h3>${escapeHtml(rec.title || "Coaching Practice Protocol")}</h3>
          </div>
          <span class="badge badge-normal">Action Plan</span>
        </div>

        ${rec.recommendation ? `<div class="analysis-block callout-box"><p style="margin:0;">${escapeHtml(rec.recommendation)}</p></div>` : ""}

        <div class="analysis-block">
          <h4>Practice Action Items</h4>
          <ol class="analysis-list action-checklist">
            ${
              actionItems.length
                ? actionItems.map((item) => `<li>${escapeHtml(item)}</li>`).join("")
                : "<li>Review trouble holes and target center-of-green lines.</li>"
            }
          </ol>
        </div>
      `;
    }
  } else {
    const ovr = analysis.overall_analysis || {};
    const ans = ovr.answer || ovr;
    const strengths = Array.isArray(ans.strengths) ? ans.strengths : [];
    const weaknesses = Array.isArray(ans.weaknesses) ? ans.weaknesses : [];

    if (diagPanel) {
      diagPanel.innerHTML = `
        <div class="card-header-row">
          <div>
            <span class="slide-eyebrow">Card 2 of 4 • Round Review</span>
            <h3>Overall Round Diagnostic</h3>
          </div>
          <span class="badge badge-normal">Normal Risk</span>
        </div>

        <div class="analysis-block callout-box">
          <strong>Summary</strong>
          <p style="margin: 0.4rem 0 0;">${escapeHtml(ans.summary || "Solid, steady round completed.")}</p>
        </div>

        <div class="diag-split">
          <div class="analysis-block">
            <h4>Strengths</h4>
            <ul class="analysis-list">
              ${strengths.map((s) => `<li>${escapeHtml(s)}</li>`).join("") || "<li>Consistent tee-to-green rhythm.</li>"}
            </ul>
          </div>
          <div class="analysis-block">
            <h4>Opportunities</h4>
            <ul class="analysis-list">
              ${weaknesses.map((w) => `<li>${escapeHtml(w)}</li>`).join("") || "<li>Tighten wedge proximity for more birdie chances.</li>"}
            </ul>
          </div>
        </div>
      `;
    }

    if (planPanel) {
      planPanel.innerHTML = `
        <div class="card-header-row">
          <div>
            <span class="slide-eyebrow">Card 3 of 4 • Next Session Focus</span>
            <h3>Practice Game Plan</h3>
          </div>
          <span class="badge badge-normal">Next Step</span>
        </div>

        <div class="analysis-block callout-box">
          <strong>Priority Focus</strong>
          <p style="margin: 0.35rem 0 0;">${escapeHtml(ans.priority || "Lag Putting & Wedge Control")}</p>
        </div>

        <div class="analysis-block">
          <h4>Recommended Next Step</h4>
          <p>${escapeHtml(ans.next_step || "Practice 20 minutes of 30-foot lag putts before next round.")}</p>
        </div>
      `;
    }
  }
}

/**
 * Render chat stream for the active round.
 */
export function renderChatMessages(container, messages) {
  container.innerHTML = "";

  if (!messages || messages.length === 0) {
    const empty = document.createElement("div");
    empty.className = "chat-msg chat-msg-assistant";
    const roleTag = document.createElement("span");
    roleTag.className = "chat-role-tag";
    roleTag.textContent = "PGA Coach";
    const body = document.createElement("div");
    body.textContent = "Ask me anything about this round — trouble holes, 3-putts, club selection, or practice drills.";
    empty.append(roleTag, body);
    container.appendChild(empty);
    return;
  }

  messages.forEach((m) => {
    const item = document.createElement("div");
    item.className = `chat-msg ${m.role === "user" ? "chat-msg-user" : "chat-msg-assistant"}`;

    const roleTag = document.createElement("span");
    roleTag.className = "chat-role-tag";
    roleTag.textContent = m.role === "user" ? "You" : "PGA Coach";

    const body = document.createElement("div");
    body.textContent = m.content;

    item.append(roleTag, body);
    container.appendChild(item);
  });

  container.scrollTop = container.scrollHeight;
}
