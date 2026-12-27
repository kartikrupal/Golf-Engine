/**
 * Runtime API Configuration
 * ---------------------------------------------------------------------------
 * Priority:
 *   1. window.__GOLF_API_URL__ (inject in production hosting / Capacitor / WebView)
 *   2. Local dev backend (http://127.0.0.1:8000/api/v1) when running on localhost
 *   3. Same-origin /api/v1 when frontend & backend are served behind one domain
 */
function resolveApiBaseUrl() {
  if (typeof window !== "undefined") {
    if (window.__GOLF_API_URL__) {
      return String(window.__GOLF_API_URL__).replace(/\/+$/, "");
    }
    const host = window.location.hostname;
    if (host === "127.0.0.1" || host === "localhost") {
      return "http://127.0.0.1:8000/api/v1";
    }
    return `${window.location.origin}/api/v1`;
  }
  return "http://127.0.0.1:8000/api/v1";
}

export const API_BASE_URL = resolveApiBaseUrl();
