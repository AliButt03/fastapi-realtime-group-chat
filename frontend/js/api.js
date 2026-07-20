import { API_BASE_URL } from "./config.js";

const TOKEN_STORAGE_KEY = "chat_access_token";

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getAccessToken() {
  return sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setAccessToken(token) {
  sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearAccessToken() {
  sessionStorage.removeItem(TOKEN_STORAGE_KEY);
}

function readableDetail(payload, fallback) {
  if (typeof payload?.detail === "string") {
    return payload.detail;
  }
  if (Array.isArray(payload?.detail)) {
    return payload.detail.map((item) => item.msg).filter(Boolean).join("; ");
  }
  return fallback;
}

export async function apiRequest(path, options = {}) {
  const { method = "GET", body, authenticated = true } = options;
  const headers = { Accept: "application/json" };
  const token = getAccessToken();

  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (authenticated && token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("The API could not be reached. Check that the backend is running.");
  }

  const isJson = response.headers.get("content-type")?.includes("application/json");
  const payload = isJson ? await response.json() : null;
  if (!response.ok) {
    throw new ApiError(
      readableDetail(payload, `Request failed with status ${response.status}`),
      response.status,
    );
  }
  return payload;
}
