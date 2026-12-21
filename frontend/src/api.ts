// Typed client for the FastAPI backend.
//
// Keys live only in this tab: in memory plus sessionStorage (cleared when
// the tab closes). Nothing secret is compiled into the bundle.

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/+$/, "");

const STORAGE_KEY = "vpn-admin.keys";

export interface Keys {
  admin: string;
  provisioning: string;
}

let keys: Keys | null = loadKeys();

function loadKeys(): Keys | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<Keys>;
    return parsed.admin ? { admin: parsed.admin, provisioning: parsed.provisioning ?? "" } : null;
  } catch {
    return null;
  }
}

export function getKeys(): Keys | null {
  return keys;
}

export function setKeys(next: Keys | null, remember: boolean): void {
  keys = next;
  if (next && remember) sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  else sessionStorage.removeItem(STORAGE_KEY);
}

// --- Response types (mirror app/schemas) ------------------------------------

export interface Envelope<T> {
  success: boolean;
  data: T | null;
  error: unknown;
}

export interface Health {
  status: string;
  database: string;
  wireguard?: string | null;
}

export interface Overview {
  api: string;
  database: string;
  wireguard: {
    status: string;
    interface: string;
    public_key: string | null;
    listen_port: number | null;
    peers_on_interface: number;
  };
  servers: { total: number; active: number } | null;
  users: { total: number; peer_enabled: number; online: number } | null;
  traffic: { rx_bytes: number; tx_bytes: number };
  online_threshold_seconds: number;
}

export interface Server {
  id: number;
  name: string;
  country: string;
  city: string;
  endpoint: string;
  port: number;
  public_key: string;
  dns: string;
  is_active: boolean;
  max_users: number;
  current_users: number;
}

export type ServerInput = Omit<Server, "id" | "current_users">;

export interface AdminUser {
  id: number;
  username: string;
  server_id: number | null;
  server_name: string | null;
  ip_address: string | null;
  public_key: string | null;
  peer_enabled: boolean;
  peer_on_interface: boolean | null;
  online: boolean;
  endpoint: string | null;
  last_handshake_at: number | null;
  handshake_age_seconds: number | null;
  rx_bytes: number;
  tx_bytes: number;
  connection_at: string | null;
}

export interface AdminUsers {
  wireguard_available: boolean;
  online_threshold_seconds: number;
  users: AdminUser[];
}

// --- Transport ------------------------------------------------------------

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

type Auth = "admin" | "provisioning" | "none";

function errorText(status: number, body: unknown): string {
  const err = (body as { error?: unknown; detail?: unknown } | null)?.error
    ?? (body as { detail?: unknown } | null)?.detail;
  if (typeof err === "string") return err;
  if (Array.isArray(err)) {
    // FastAPI validation errors: [{loc: [...], msg: "..."}]
    return err
      .map((e: { loc?: unknown[]; msg?: string }) =>
        `${(e.loc ?? []).filter((p) => p !== "body").join(".")}: ${e.msg ?? ""}`)
      .join(" · ");
  }
  return `HTTP ${status}`;
}

async function request<T>(method: string, path: string, auth: Auth, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth !== "none") {
    const key = auth === "admin" ? keys?.admin : keys?.provisioning;
    if (!key) {
      throw new ApiError(0, auth === "admin" ? "مفتاح الإدارة غير مُدخل" : "مفتاح التزويد غير مُدخل");
    }
    headers[auth === "admin" ? "X-Admin-Key" : "X-Provisioning-Key"] = key;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, `تعذّر الوصول إلى الـ API على ${API_BASE_URL}`);
  }

  const text = await res.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    // Non-JSON (e.g. a proxy error page)
  }
  if (!res.ok) throw new ApiError(res.status, errorText(res.status, parsed));
  return parsed as T;
}

async function unwrap<T>(p: Promise<Envelope<T>>): Promise<T> {
  const env = await p;
  if (!env.success || env.data === null) throw new ApiError(200, errorText(200, env));
  return env.data;
}

// --- Endpoints -------------------------------------------------------------

export const api = {
  // /health reports success=false when the DB is down but still returns data.
  health: () => request<Envelope<Health>>("GET", "/health", "none"),
  overview: () => request<Envelope<Overview>>("GET", "/admin/overview", "admin"),

  servers: () => request<Server[]>("GET", "/servers/", "admin"),
  createServer: (input: Omit<ServerInput, "is_active">) =>
    request<Server>("POST", "/servers/", "admin", input),
  updateServer: (id: number, input: Partial<ServerInput>) =>
    request<Server>("PUT", `/servers/${id}`, "admin", input),
  deleteServer: (id: number) => request<{ success: boolean }>("DELETE", `/servers/${id}`, "admin"),

  users: () => unwrap(request<Envelope<AdminUsers>>("GET", "/admin/users", "admin")),
  connectUser: (id: number) => unwrap(request<Envelope<unknown>>("POST", `/admin/users/${id}/connect`, "admin")),
  disconnectUser: (id: number) =>
    unwrap(request<Envelope<unknown>>("POST", `/admin/users/${id}/disconnect`, "admin")),
  deleteUser: (id: number) => unwrap(request<Envelope<unknown>>("DELETE", `/admin/users/${id}`, "admin")),

  provision: (input: { serverid: number; username: string; password: string }) =>
    unwrap(request<Envelope<{ config: string }>>("POST", "/users/gitconfig", "provisioning", input)),
};
