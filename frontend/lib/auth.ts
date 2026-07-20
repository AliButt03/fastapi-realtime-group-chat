import { API_BASE_URL } from "./config";
import {
  apiRequest,
  clearAccessToken,
  getAccessToken,
  setAccessToken,
} from "./api";
import type {
  AccessTokenResponse,
  LoginInput,
  RegisterInput,
  User,
} from "./types";


export function registerAccount(input: RegisterInput): Promise<User> {
  return apiRequest<User>("/auth/register", {
    method: "POST",
    body: input,
    authenticated: false,
  });
}


export async function login(input: LoginInput): Promise<void> {
  const response = await apiRequest<AccessTokenResponse>("/auth/login", {
    method: "POST",
    body: input,
    authenticated: false,
  });
  setAccessToken(response.access_token);
}


export function getCurrentUser(): Promise<User> {
  return apiRequest<User>("/auth/me");
}


export function logout(): void {
  clearAccessToken();
}


export function hasSession(): boolean {
  return Boolean(getAccessToken());
}


export function startGoogleLogin(): void {
  window.location.assign(`${API_BASE_URL}/auth/google/login`);
}


export function consumeGoogleLoginFragment(): boolean {
  const parameters = new URLSearchParams(window.location.hash.slice(1));
  const token = parameters.get("access_token");
  if (!token) return false;

  // FastAPI places its application JWT in the fragment after Google OIDC.
  // Fragments are not sent to web servers; we copy it to sessionStorage and
  // immediately remove it from browser history/address-bar state.
  setAccessToken(token);
  window.history.replaceState(
    null,
    "",
    `${window.location.pathname}${window.location.search}`,
  );
  return true;
}
