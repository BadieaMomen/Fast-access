import { useState, type FormEvent } from "react";
import { API_BASE_URL, ApiError, api, setKeys, type Keys } from "../api";
import { errorMessage } from "./ui";

/** Collects the admin (and optional provisioning) key and verifies it
 *  against /admin/overview before entering the dashboard. */
export function SignIn({ onSignedIn }: { onSignedIn: (keys: Keys) => void }) {
  const [admin, setAdmin] = useState("");
  const [provisioning, setProvisioning] = useState("");
  const [remember, setRemember] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const keys = { admin: admin.trim(), provisioning: provisioning.trim() };
    setKeys(keys, false); // in memory only until verified
    try {
      await api.overview();
      setKeys(keys, remember);
      onSignedIn(keys);
    } catch (err) {
      setKeys(null, false);
      setError(err instanceof ApiError && err.status === 401 ? "مفتاح الإدارة غير صحيح" : errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="signin-wrap">
      <form className="card signin" onSubmit={submit}>
        <div className="brand brand-large">
          <span className="brand-mark" aria-hidden="true">◆</span> لوحة إدارة VPN
        </div>
        <p className="muted">
          الـ API: <code dir="ltr">{API_BASE_URL}</code>
        </p>

        <label className="field">
          <span>مفتاح الإدارة <code>X-Admin-Key</code></span>
          <input type="password" dir="ltr" autoComplete="off" required minLength={32}
            value={admin} onChange={(e) => setAdmin(e.target.value)} />
        </label>

        <label className="field">
          <span>مفتاح التزويد <code>X-Provisioning-Key</code> <em className="muted">(لإنشاء العملاء فقط، اختياري)</em></span>
          <input type="password" dir="ltr" autoComplete="off"
            value={provisioning} onChange={(e) => setProvisioning(e.target.value)} />
        </label>

        <label className="check">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          تذكّر المفاتيح في هذا التبويب فقط (تُمسح عند إغلاقه)
        </label>

        {error && <div className="banner banner-error">{error}</div>}

        <button className="btn btn-primary btn-block" disabled={busy || !admin}>
          {busy ? "جارٍ التحقق…" : "دخول"}
        </button>
      </form>
    </div>
  );
}
