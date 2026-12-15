const IS_CAPACITOR =
  typeof window !== "undefined" &&
  (Boolean(window.Capacitor?.isNativePlatform?.()) ||
    window.location.protocol === "capacitor:" ||
    (window.location.hostname === "localhost" && window.location.port === ""));

export const IS_LOCAL =
  !IS_CAPACITOR &&
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");

// Update this URL to match your current Render / VPS backend deployment
export const BACKEND_ORIGIN = IS_LOCAL
  ? "http://localhost:8080"
  : "https://yunay-algo-backend.onrender.com";

export const API_URL = `${BACKEND_ORIGIN}/api`;
export const WS_URL = BACKEND_ORIGIN.replace(/^http/, "ws") + "/api/ws-chart";
export const QP_API_BASE = `${BACKEND_ORIGIN}/qp`;
