const runtimeConfig = window.__CHAT_APP_CONFIG__;

if (!runtimeConfig?.backendBaseUrl) {
  throw new Error("Frontend runtime configuration is unavailable");
}

export const API_BASE_URL = `${runtimeConfig.backendBaseUrl}/api/v1`;
