import { useState, type FormEvent } from "react";
import { ApiError, api, type Server, type ServerInput } from "../api";
import { ErrorBanner, Modal, StatusPill, errorMessage, useLoader, useNotice } from "../components/ui";

const EMPTY: ServerInput = {
  name: "",
  country: "",
  city: "",
  endpoint: "",
  port: 51820,
  public_key: "",
  dns: "1.1.1.1, 1.0.0.1",
  max_users: 100,
  is_active: true,
};

export function Servers({ onChanged }: { onChanged?: () => void }) {
  const servers = useLoader(() => api.servers());
  const notice = useNotice();
  const [editing, setEditing] = useState<Server | "new" | null>(null);

  const remove = async (server: Server) => {
    if (!window.confirm(`حذف السيرفر "${server.name}"؟`)) return;
    try {
      await api.deleteServer(server.id);
      notice("ok", `تم حذف ${server.name}`);
      void servers.reload();
      onChanged?.();
    } catch (err) {
      notice(
        "error",
        err instanceof ApiError && err.status === 409
          ? `لا يمكن حذف "${server.name}": عليه مستخدمون. احذفهم أولاً أو عطّل السيرفر (تعديل ← غير نشط).`
          : errorMessage(err),
      );
    }
  };

  return (
    <section>
      <header className="page-head">
        <div>
          <h1>السيرفرات</h1>
          <p className="muted">البيانات هنا هي ما يُكتب في ملفات إعداد العملاء (Endpoint و PublicKey و DNS).</p>
        </div>
        <button className="btn btn-primary" onClick={() => setEditing("new")}>＋ سيرفر جديد</button>
      </header>

      {servers.error && <ErrorBanner message={servers.error} onRetry={servers.reload} />}

      <div className="card table-card">
        <table>
          <thead>
            <tr>
              <th>الاسم</th>
              <th>الموقع</th>
              <th>Endpoint</th>
              <th>الحالة</th>
              <th>السعة</th>
              <th>DNS</th>
              <th aria-label="إجراءات" />
            </tr>
          </thead>
          <tbody>
            {servers.data?.map((s) => {
              const pct = s.max_users ? Math.min(100, Math.round((s.current_users / s.max_users) * 100)) : 0;
              return (
                <tr key={s.id}>
                  <td>
                    <strong>{s.name}</strong>
                    <div className="muted small">#{s.id}</div>
                  </td>
                  <td>{s.city}، {s.country}</td>
                  <td dir="ltr" className="mono">{s.endpoint}:{s.port}</td>
                  <td>{s.is_active ? <StatusPill tone="ok">نشط</StatusPill> : <StatusPill tone="muted">معطّل</StatusPill>}</td>
                  <td>
                    <div className="capacity">
                      <span>{s.current_users} / {s.max_users}</span>
                      <div className="bar"><div className={`bar-fill ${pct >= 90 ? "bar-hot" : ""}`} style={{ width: `${pct}%` }} /></div>
                    </div>
                  </td>
                  <td dir="ltr" className="mono small">{s.dns}</td>
                  <td className="actions">
                    <button className="btn btn-small" onClick={() => setEditing(s)}>تعديل</button>
                    <button className="btn btn-small btn-danger" onClick={() => remove(s)}>حذف</button>
                  </td>
                </tr>
              );
            })}
            {servers.data?.length === 0 && (
              <tr><td colSpan={7} className="empty">لا توجد سيرفرات بعد. أضف السيرفر الحالي ببياناته من <code>/etc/wireguard/server_public.key</code>.</td></tr>
            )}
            {!servers.data && servers.loading && <tr><td colSpan={7} className="empty">جارٍ التحميل…</td></tr>}
          </tbody>
        </table>
      </div>

      {editing && (
        <ServerForm
          server={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            void servers.reload();
            onChanged?.();
          }}
        />
      )}
    </section>
  );
}

function ServerForm({ server, onClose, onSaved }: {
  server: Server | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const notice = useNotice();
  const [form, setForm] = useState<ServerInput>(server ? { ...server } : EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const set = <K extends keyof ServerInput>(key: K, value: ServerInput[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const payload = { ...form, endpoint: form.endpoint.trim(), public_key: form.public_key.trim() };
    try {
      if (server) {
        await api.updateServer(server.id, payload);
      } else {
        const { is_active, ...create } = payload;
        const created = await api.createServer(create);
        // POST /servers/ always creates active servers; apply "inactive" after.
        if (!is_active) await api.updateServer(created.id, { is_active: false });
      }
      notice("ok", server ? "تم حفظ التعديلات" : "تمت إضافة السيرفر");
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={server ? `تعديل ${server.name}` : "سيرفر جديد"} onClose={onClose}>
      <form className="form-grid" onSubmit={submit}>
        <label className="field">
          <span>الاسم</span>
          <input required maxLength={100} value={form.name} onChange={(e) => set("name", e.target.value)} />
        </label>
        <label className="field">
          <span>الدولة</span>
          <input required maxLength={100} value={form.country} onChange={(e) => set("country", e.target.value)} />
        </label>
        <label className="field">
          <span>المدينة</span>
          <input required maxLength={100} value={form.city} onChange={(e) => set("city", e.target.value)} />
        </label>
        <label className="field">
          <span>Endpoint (IP العام أو دومين)</span>
          <input required dir="ltr" maxLength={255} placeholder="203.0.113.10" value={form.endpoint}
            onChange={(e) => set("endpoint", e.target.value)} />
        </label>
        <label className="field">
          <span>المنفذ UDP</span>
          <input required dir="ltr" type="number" min={1} max={65535} value={form.port}
            onChange={(e) => set("port", Number(e.target.value))} />
        </label>
        <label className="field">
          <span>الحد الأقصى للمستخدمين</span>
          <input required dir="ltr" type="number" min={1} value={form.max_users}
            onChange={(e) => set("max_users", Number(e.target.value))} />
        </label>
        <label className="field span-2">
          <span>المفتاح العام للسيرفر (ناتج <code dir="ltr">sudo wg show wg0 public-key</code>)</span>
          <input required dir="ltr" className="mono" pattern={"[A-Za-z0-9+\\/]{42}[AEIMQUYcgkosw048]="}
            title="مفتاح WireGuard عام: 44 حرفاً بصيغة base64 ينتهي بـ ="
            value={form.public_key} onChange={(e) => set("public_key", e.target.value)} />
        </label>
        <label className="field span-2">
          <span>DNS للعملاء</span>
          <input required dir="ltr" maxLength={100} value={form.dns} onChange={(e) => set("dns", e.target.value)} />
        </label>
        <label className="check span-2">
          <input type="checkbox" checked={form.is_active} onChange={(e) => set("is_active", e.target.checked)} />
          نشط (يقبل إنشاء عملاء واتصالات جديدة)
        </label>

        {server && (form.endpoint !== server.endpoint || form.public_key !== server.public_key || form.port !== server.port) && (
          <div className="banner banner-warn span-2">
            تغيير Endpoint أو المنفذ أو المفتاح لا يحدّث ملفات العملاء الموجودة على الأجهزة؛ يجب تعديلها يدوياً أو إعادة إنشاء العملاء.
          </div>
        )}
        {error && <div className="banner banner-error span-2">{error}</div>}

        <div className="row gap span-2 end">
          <button type="button" className="btn" onClick={onClose}>إلغاء</button>
          <button className="btn btn-primary" disabled={busy}>{busy ? "جارٍ الحفظ…" : "حفظ"}</button>
        </div>
      </form>
    </Modal>
  );
}
