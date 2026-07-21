const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "");

if (!apiBaseUrl) {
  throw new Error("NEXT_PUBLIC_API_BASE_URL is required");
}

export const API_BASE_URL = apiBaseUrl;

const websocketUrl = new URL(apiBaseUrl);
if (websocketUrl.protocol !== "http:" && websocketUrl.protocol !== "https:") {
  throw new Error("NEXT_PUBLIC_API_BASE_URL must use http or https");
}
websocketUrl.protocol = websocketUrl.protocol === "https:" ? "wss:" : "ws:";

export const WEBSOCKET_BASE_URL = websocketUrl.toString().replace(/\/$/, "");
