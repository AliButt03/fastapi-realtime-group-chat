import { API_BASE_URL } from "./config.js";
import {
  apiRequest,
  clearAccessToken,
  getAccessToken,
  setAccessToken,
} from "./api.js";

export function registerAccount(account) {
  return apiRequest("/auth/register", {
    method: "POST",
    body: account,
    authenticated: false,
  });
}

export async function login(credentials) {
  const token = await apiRequest("/auth/login", {
    method: "POST",
    body: credentials,
    authenticated: false,
  });
  setAccessToken(token.access_token);
}

export function getCurrentUser() {
  return apiRequest("/auth/me");
}

export function logout() {
  clearAccessToken();
}

export function hasSession() {
  return Boolean(getAccessToken());
}

export function startGoogleLogin() {
  window.location.assign(`${API_BASE_URL}/auth/google/login`);
}

export function consumeGoogleLoginFragment() {
  const parameters = new URLSearchParams(window.location.hash.slice(1));
  const token = parameters.get("access_token");
  if (!token) {
    return false;
  }

  setAccessToken(token);
  window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
  return true;
}
