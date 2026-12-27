/**
 * API Client Module for Golf Intelligence Engine
 * ---------------------------------------------------------------------------
 * Google Sign-In only auth, strict 503 health gate, isolated player rounds,
 * LangGraph AI debriefs, and interactive PGA Coach chat.
 */

import { API_BASE_URL } from "./config.js";

export { API_BASE_URL };
export const USE_MOCK = false;

const TOKEN_STORAGE_KEY = "golf_engine_auth_token_v1";
let unauthorizedHandler = null;
let serviceDownHandler = null;

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = typeof fn === "function" ? fn : null;
}

export function setServiceDownHandler(fn) {
  serviceDownHandler = typeof fn === "function" ? fn : null;
}

export function getAuthToken() {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setAuthToken(token) {
  try {
    if (token) window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    else window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage issues
  }
}

export function clearAuthToken() {
  setAuthToken(null);
}

async function requestJson(path, options = {}, { skipAuthRedirect = false } = {}) {
  const token = getAuthToken();
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (token && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`;
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  } catch {
    const err = new Error("Unable to reach server.");
    err.status = 503;
    if (serviceDownHandler) serviceDownHandler(503, err.message);
    throw err;
  }

  if (response.status >= 500) {
    let detail = "Service temporarily unavailable.";
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      // Ignore non-JSON error
    }
    const err = new Error(detail);
    err.status = response.status;
    if (response.status === 503 && serviceDownHandler) {
      serviceDownHandler(response.status, detail);
    }
    throw err;
  }

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const errBody = await response.json();
      detail = Array.isArray(errBody.detail)
        ? errBody.detail.map((d) => d.msg || String(d)).join(", ")
        : errBody.detail || detail;
    } catch {
      // Ignore non-JSON body
    }
    if (response.status === 401 && !skipAuthRedirect && unauthorizedHandler) {
      clearAuthToken();
      unauthorizedHandler(detail);
    }
    const err = new Error(detail);
    err.status = response.status;
    throw err;
  }

  return response.json();
}

// ── Health & Auth ───────────────────────────────────────────────────────────

export async function checkHealth() {
  return requestJson("/health", {}, { skipAuthRedirect: true });
}

export async function getAuthConfig() {
  return requestJson("/auth/config", {}, { skipAuthRedirect: true });
}

export async function loginWithGoogle(credential) {
  const data = await requestJson(
    "/auth/google",
    {
      method: "POST",
      body: JSON.stringify({ credential }),
    },
    { skipAuthRedirect: true }
  );
  if (data.access_token) setAuthToken(data.access_token);
  return data;
}

export async function getCurrentUser() {
  return requestJson("/auth/me", {}, { skipAuthRedirect: true });
}

export async function updateProfile(payload) {
  return requestJson("/auth/profile", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function checkUsernameAvailability(username) {
  const qs = new URLSearchParams({ username: String(username || "").trim() });
  return requestJson(`/auth/check-username?${qs.toString()}`);
}

// ── Courses ─────────────────────────────────────────────────────────────────

export async function getCourses() {
  return requestJson("/courses", {}, { skipAuthRedirect: true });
}

export async function getCourseDetails(courseId) {
  return requestJson(`/courses/${courseId}`, {}, { skipAuthRedirect: true });
}

// ── Rounds (Authenticated & Isolated per Google Account) ────────────────────

export async function getRounds() {
  return requestJson("/rounds");
}

export async function getRoundDetails(roundId) {
  return requestJson(`/rounds/${roundId}`);
}

export async function createDraftRound(payload) {
  return requestJson("/rounds", {
    method: "POST",
    body: JSON.stringify({
      course_id: Number(payload.course_id),
      tee_key: payload.tee_key,
      tee_label: payload.tee_label,
      played_at: payload.played_at,
      notes: payload.notes || null,
    }),
  });
}

export async function upsertHoleScore(roundId, holeNumber, holeData, { keepalive = false } = {}) {
  return requestJson(`/rounds/${roundId}/holes/${holeNumber}`, {
    method: "PUT",
    keepalive,
    body: JSON.stringify({
      strokes: Number(holeData.strokes),
      putts: Number(holeData.putts),
      gir: Boolean(holeData.gir),
      fairway_hit: Number(holeData.par) === 3 ? false : Boolean(holeData.fairway_hit),
      penalty_strokes: Number(holeData.penalty_strokes || 0),
      lost_balls: Number(holeData.lost_balls || 0),
      water_hazard: Boolean(holeData.water_hazard),
      out_of_bounds: Boolean(holeData.out_of_bounds),
      chips: Number(holeData.chips || 0),
    }),
  });
}

export async function deleteRound(roundId) {
  return requestJson(`/rounds/${roundId}`, { method: "DELETE" });
}

export async function analyzeRound(roundId) {
  return requestJson(`/rounds/${roundId}/analyze`, { method: "POST" });
}

export async function sendCoachMessage(roundId, message, history = []) {
  return requestJson(`/rounds/${roundId}/chat`, {
    method: "POST",
    body: JSON.stringify({ message, history }),
  });
}
