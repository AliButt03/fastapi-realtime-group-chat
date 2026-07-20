import { API_BASE_URL } from "./config";


const TOKEN_STORAGE_KEY = "chat_access_token";


export class ApiError extends Error {
  constructor(message: string, public readonly status = 0) {
    super(message);
    this.name = "ApiError";
  }
}


export function getAccessToken(): string | null {
  return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
}


export function setAccessToken(token: string): void {
  // sessionStorage keeps the JWT scoped to this browser tab and clears it when
  // the tab closes. The token is still attached explicitly to each API call.
  window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
}


export function clearAccessToken(): void {
  window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
}


interface ApiRequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
  authenticated?: boolean;
  signal?: AbortSignal;
}


function readableDetail(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object" || !("detail" in payload)) {
    return fallback;
  }

  const detail = payload.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => (
        item && typeof item === "object" && "msg" in item
          ? String(item.msg)
          : ""
      ))
      .filter(Boolean)
      .join("; ");
  }
  return fallback;
}


export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const { method = "GET", body, authenticated = true, signal } = options;
  const headers = new Headers({ Accept: "application/json" });
  const token = getAccessToken();

  if (body !== undefined) headers.set("Content-Type", "application/json");
  if (authenticated && token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    // Components call a feature helper, which delegates here. This is the
    // single browser -> FastAPI boundary for URL construction, JWT headers,
    // JSON serialization, cache behavior, and normalized transport errors.
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      signal,
    });
  } catch (error) {
    // Polling cleanup intentionally aborts fetch. Preserve that abort so the
    // polling hook can treat it as lifecycle cleanup rather than an API error.
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new ApiError("The API could not be reached. Check that FastAPI is running.");
  }

  const contentType = response.headers.get("content-type");
  const payload: unknown = contentType?.includes("application/json")
    ? await response.json()
    : null;
  if (!response.ok) {
    throw new ApiError(
      readableDetail(payload, `Request failed with status ${response.status}`),
      response.status,
    );
  }
  return payload as T;
}
