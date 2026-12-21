export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  const value = bytes / 1024 ** i;
  return `${value.toFixed(value >= 100 || i === 0 ? 0 : 1)} ${units[i]}`;
}

export function formatAge(seconds: number | null): string {
  if (seconds === null) return "لم يحدث";
  if (seconds < 60) return `منذ ${seconds} ث`;
  if (seconds < 3600) return `منذ ${Math.floor(seconds / 60)} د`;
  if (seconds < 86400) return `منذ ${Math.floor(seconds / 3600)} س`;
  return `منذ ${Math.floor(seconds / 86400)} يوم`;
}

export function formatTime(date: Date): string {
  return date.toLocaleTimeString("ar", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

/** WireGuard apps limit tunnel names to 15 chars of [a-zA-Z0-9_=+.-]. */
export function tunnelFileName(username: string): string {
  const safe = username.replace(/[^a-zA-Z0-9_=+.-]/g, "").slice(0, 15) || "vpn";
  return `${safe}.conf`;
}

export function generatePassword(length = 20): string {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789";
  const bytes = crypto.getRandomValues(new Uint32Array(length));
  return Array.from(bytes, (b) => alphabet[b % alphabet.length]).join("");
}
