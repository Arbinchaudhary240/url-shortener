const TOKEN_KEY = "url-shortener.tokens";
const REFRESH_PATH = "/api/auth/token/refresh/";
let refreshRequest;

export function readTokens() {
  try {
    return JSON.parse(sessionStorage.getItem(TOKEN_KEY) || "null");
  } catch {
    sessionStorage.removeItem(TOKEN_KEY);
    return null;
  }
}

export function saveTokens(tokens) {
  sessionStorage.setItem(TOKEN_KEY, JSON.stringify(tokens));
}

export function clearTokens() {
  sessionStorage.removeItem(TOKEN_KEY);
}

async function send(path, { method, body, accessToken }) {
  return fetch(path, {
    method,
    headers: {
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
}

async function readResponse(response) {
  if (response.status === 204) return null;
  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const detail = typeof data === "object" && data
      ? data.detail || Object.values(data).flat().join(" ")
      : data;
    throw new Error(detail || `Request failed (${response.status}).`);
  }
  return data;
}

async function refreshAccessToken() {
  if (refreshRequest) return refreshRequest;

  refreshRequest = (async () => {
    const tokens = readTokens();
    if (!tokens?.refresh) throw new Error("Your session has expired. Sign in again.");

    const response = await send(REFRESH_PATH, {
      method: "POST",
      body: { refresh: tokens.refresh },
    });
    const refreshed = await readResponse(response);
    const nextTokens = {
      ...tokens,
      ...refreshed,
      refresh: refreshed.refresh || tokens.refresh,
    };
    saveTokens(nextTokens);
    return nextTokens.access;
  })();

  try {
    return await refreshRequest;
  } catch (error) {
    clearTokens();
    window.dispatchEvent(new Event("auth:expired"));
    throw error;
  } finally {
    refreshRequest = null;
  }
}

export async function apiRequest(
  path,
  { method = "GET", body, authenticated = true } = {},
) {
  const tokens = readTokens();
  let response = await send(path, {
    method,
    body,
    accessToken: authenticated ? tokens?.access : undefined,
  });

  if (
    response.status === 401 &&
    authenticated &&
    tokens?.refresh &&
    path !== REFRESH_PATH
  ) {
    const accessToken = await refreshAccessToken();
    response = await send(path, { method, body, accessToken });
  }

  return readResponse(response);
}
