import { useMemo, useState, type FormEvent } from "react";
import { api, getKeys, type AdminUser, type Server } from "../api";
import { ConfigResult } from "../components/ConfigResult";
import { ErrorBanner, Modal, StatusPill, errorMessage, useLoader, useNotice } from "../components/ui";
import { formatAge, formatBytes, formatTime, generatePassword } from "../format";

const REFRESH_MS = 10_000;

/** One status per row, ordered by what the admin should act on first. */
function peerState(u: AdminUser, wgAvailable: boolean) {
  if (u.online) return <StatusPill tone="ok">متصل الآن</StatusPill>;
  if (!u.peer_enabled) return <StatusPill tone="muted">مفصول</StatusPill>;
  if (wgAvailable && u.peer_on_interface === false) {
    return <StatusPill tone="bad">مفعّل لكنه غير موجود على wg0</StatusPill>;
  }
  if (u.last_handshake_at === null) return <StatusPill tone="warn">مفعّل · لم يحدث handshake</StatusPill>;
  return <StatusPill tone="warn">مفعّل · خامل</StatusPill>;
}

export function Users() {
  const users = useLoader(() => api.users(), REFRESH_MS);
  const servers = useLoader(() => api.servers());
  const notice = useNotice();
  const [busyId, setBusyId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState("");

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = users.data?.users ?? [];
    return q ? list.filter((u) => `${u.username} ${u.ip_address ?? ""} ${u.server_name ?? ""}`.toLowerCase().includes(q)) : list;
  }, [users.data, query]);

  const act = async (user: AdminUser, action: "connect" | "disconnect" | "delete") => {
    if (action === "delete" && !window.confirm(`حذف "${user.username}" نهائياً؟ سيُزال الـ peer من wg0 ويتوقف نفقه فوراً.`)) return;
    if (action === "disconnect" && !window.confirm(`فصل "${user.username}"؟ سيتوقف نفقه حتى يُعاد الاتصال.`)) return;
    setBusyId(user.id);
    try {
      if (action === "connect") await api.connectUser(user.id);
      if (action === "disconnect") await api.disconnectUser(user.id);
      if (action === "delete") await api.deleteUser(user.id);
      notice("ok", {
        connect: `تمت إضافة peer ${user.username} إلى wg0`,
        disconnect: `تم فصل ${user.username}`,
        delete: `تم حذف ${user.username}`,
      }[action]);
      await users.reload();
      if (action === "delete") void servers.reload();
    } catch (err) {
      notice("error", `${user.username}: ${errorMessage(err)}`);
    } finally {
      setBusyId(null);
    }
  };

  const wgAvailable = users.data?.wireguard_available ?? true;

  return (
    <section>
      <header className="page-head">
        <div>
          <h1>العملاء والاتصالات</h1>
          <p className="muted">
            تحديث تلقائي كل {REFRESH_MS / 1000} ثوانٍ
            {users.updatedAt && <> · آخر تحديث {formatTime(users.updatedAt)}</>}
          </p>
        </div>
        <div className="row gap">
          <input className="search" type="search" placeholder="بحث بالاسم أو IP…" value={query}
            onChange={(e) => setQuery(e.target.value)} />
          <button className="btn btn-primary" onClick={() => setCreating(true)}>＋ عميل جديد</button>
        </div>
      </header>

      {users.error && <ErrorBanner message={users.error} onRetry={users.reload} />}
      {users.data && !wgAvailable && (
        <div className="banner banner-warn">
          تعذّرت قراءة <code>wg0</code>: الحالة الحية (handshake والبيانات) غير متاحة، والاتصال سيفشل حتى تعود الواجهة.
        </div>
      )}

      <div className="card table-card">
        <table>
          <thead>
            <tr>
              <th>العميل</th>
              <th>السيرفر</th>
              <th>IP</th>
              <th>الحالة</th>
              <th>آخر Handshake</th>
              <th>رفع ↑</th>
              <th>تنزيل ↓</th>
              <th aria-label="إجراءات" />
            </tr>
          </thead>
          <tbody>
            {rows.map((u) => (
              <tr key={u.id}>
                <td>
                  <strong>{u.username}</strong>
                  <div className="muted small">#{u.id}{u.endpoint && <> · <span dir="ltr">{u.endpoint}</span></>}</div>
                </td>
                <td>{u.server_name ?? <span className="muted">—</span>}</td>
                <td dir="ltr" className="mono">{u.ip_address ?? "—"}</td>
                <td>{peerState(u, wgAvailable)}</td>
                <td>{u.peer_on_interface ? formatAge(u.handshake_age_seconds) : <span className="muted">—</span>}</td>
                {/* rx on the server = what the client uploaded */}
                <td className="num">{formatBytes(u.rx_bytes)}</td>
                <td className="num">{formatBytes(u.tx_bytes)}</td>
                <td className="actions">
                  {/* Connect is also offered when enabled-but-missing, to re-add the peer. */}
                  {(!u.peer_enabled || u.peer_on_interface === false) && (
                    <button className="btn btn-small btn-primary" disabled={busyId === u.id} onClick={() => act(u, "connect")}>
                      اتصال
                    </button>
                  )}
                  {u.peer_enabled && (
                    <button className="btn btn-small" disabled={busyId === u.id} onClick={() => act(u, "disconnect")}>
                      فصل
                    </button>
                  )}
                  <button className="btn btn-small btn-danger" disabled={busyId === u.id} onClick={() => act(u, "delete")}>
                    حذف
                  </button>
                </td>
              </tr>
            ))}
            {users.data && rows.length === 0 && (
              <tr><td colSpan={8} className="empty">{query ? "لا نتائج" : "لا يوجد عملاء بعد."}</td></tr>
            )}
            {!users.data && users.loading && <tr><td colSpan={8} className="empty">جارٍ التحميل…</td></tr>}
          </tbody>
        </table>
      </div>

      <details className="card legend">
        <summary>معنى الحالات</summary>
        <ul>
          <li><StatusPill tone="ok">متصل الآن</StatusPill> handshake خلال آخر {users.data?.online_threshold_seconds ?? 180} ثانية.</li>
          <li><StatusPill tone="warn">مفعّل · خامل</StatusPill> الـ peer على wg0 لكن الجهاز نائم أو النفق مطفأ. طبيعي، ويبقى بعد إعادة التشغيل.</li>
          <li><StatusPill tone="warn">مفعّل · لم يحدث handshake</StatusPill> حزم الجهاز لم تصل أبداً: تحقق من Cloud Firewall (UDP 51820) ومن Endpoint و PublicKey في ملف الجهاز.</li>
          <li><StatusPill tone="bad">مفعّل لكنه غير موجود على wg0</StatusPill> قاعدة البيانات والواجهة غير متطابقتين (مثلاً بعد إعادة تشغيل wg0). اضغط «اتصال» لإعادة إضافته.</li>
          <li><StatusPill tone="muted">مفصول</StatusPill> تم فصله؛ النفق لا يعمل حتى «اتصال».</li>
        </ul>
      </details>

      {creating && (
        <CreateClient
          servers={servers.data ?? []}
          onClose={() => setCreating(false)}
          onCreated={() => {
            void users.reload();
            void servers.reload();
          }}
          findUser={async (username) => (await api.users()).users.find((u) => u.username === username) ?? null}
        />
      )}
    </section>
  );
}

function CreateClient({ servers, onClose, onCreated, findUser }: {
  servers: Server[];
  onClose: () => void;
  onCreated: () => void;
  findUser: (username: string) => Promise<AdminUser | null>;
}) {
  const notice = useNotice();
  const active = servers.filter((s) => s.is_active && s.current_users < s.max_users);
  const [serverId, setServerId] = useState<number>(active[0]?.id ?? 0);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState(() => generatePassword());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{ username: string; config: string } | null>(null);
  const [connected, setConnected] = useState(false);
  const hasProvisioningKey = Boolean(getKeys()?.provisioning);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { config } = await api.provision({ serverid: serverId, username: username.trim(), password });
      setResult({ username: username.trim(), config });
      onCreated();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const connectNow = async () => {
    if (!result) return;
    setBusy(true);
    try {
      const user = await findUser(result.username);
      if (!user) throw new Error("لم يُعثر على المستخدم بعد إنشائه");
      await api.connectUser(user.id);
      setConnected(true);
      notice("ok", `تمت إضافة ${result.username} إلى wg0`);
      onCreated();
    } catch (err) {
      notice("error", errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const close = () => {
    if (result && !window.confirm("إغلاق النافذة يحذف الإعداد من الذاكرة نهائياً. هل حفظته أو مسحته؟")) return;
    onClose();
  };

  return (
    <Modal title={result ? `إعداد ${result.username}` : "عميل جديد"} onClose={close} wide={Boolean(result)}>
      {result ? (
        <>
          <ConfigResult
            username={result.username}
            config={result.config}
            connectAction={
              connected
                ? <StatusPill tone="ok">مضاف إلى wg0</StatusPill>
                : <button className="btn btn-primary" disabled={busy} onClick={connectNow}>اتصال الآن</button>
            }
          />
          <div className="row end"><button className="btn" onClick={close}>تم</button></div>
        </>
      ) : (
        <form className="form-grid" onSubmit={submit}>
          {!hasProvisioningKey && (
            <div className="banner banner-warn span-2">
              لم تُدخل مفتاح التزويد (<code>X-Provisioning-Key</code>) عند الدخول. اخرج وأدخله لتتمكن من إنشاء العملاء.
            </div>
          )}
          <label className="field span-2">
            <span>السيرفر</span>
            <select required value={serverId} onChange={(e) => setServerId(Number(e.target.value))}>
              {active.length === 0 && <option value={0}>لا يوجد سيرفر نشط بسعة متاحة</option>}
              {active.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} — {s.city} ({s.current_users}/{s.max_users})
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>اسم المستخدم</span>
            <input required dir="ltr" minLength={3} maxLength={50} autoComplete="off"
              value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label className="field">
            <span>كلمة المرور (12 حرفاً على الأقل)</span>
            <div className="row gap">
              <input required dir="ltr" className="mono grow" minLength={12} maxLength={256} autoComplete="new-password"
                value={password} onChange={(e) => setPassword(e.target.value)} />
              <button type="button" className="btn" onClick={() => setPassword(generatePassword())} title="توليد">↻</button>
            </div>
          </label>
          <p className="muted small span-2">
            كلمة المرور لتسجيل دخول العميل في التطبيقات لاحقاً؛ انسخها وأعطها للعميل.
          </p>
          {error && <div className="banner banner-error span-2">{error}</div>}
          <div className="row gap span-2 end">
            <button type="button" className="btn" onClick={onClose}>إلغاء</button>
            <button className="btn btn-primary" disabled={busy || !hasProvisioningKey || !serverId}>
              {busy ? "جارٍ الإنشاء…" : "إنشاء وتوليد الإعداد"}
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}
