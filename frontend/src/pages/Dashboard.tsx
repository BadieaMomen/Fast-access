import { api } from "../api";
import { ErrorBanner, StatCard, StatusPill, useLoader } from "../components/ui";
import { formatBytes, formatTime } from "../format";

const REFRESH_MS = 15_000;

export function Dashboard() {
  // /health needs no key and still answers when the admin routes fail, so
  // it is loaded separately: the two together show which layer is broken.
  const health = useLoader(() => api.health(), REFRESH_MS);
  const overview = useLoader(async () => (await api.overview()).data, REFRESH_MS);

  const checkNow = () => {
    void health.reload();
    void overview.reload();
  };

  const h = health.data?.data;
  const o = overview.data;
  const apiUp = health.data !== null && !health.error;
  const dbOk = h?.database === "ok";
  const wgOk = (o?.wireguard.status ?? h?.wireguard) === "ok";
  const busy = health.loading || overview.loading;

  return (
    <section>
      <header className="page-head">
        <div>
          <h1>النظرة العامة</h1>
          <p className="muted">
            تحديث تلقائي كل {REFRESH_MS / 1000} ثانية
            {overview.updatedAt && <> · آخر تحديث {formatTime(overview.updatedAt)}</>}
          </p>
        </div>
        <button className="btn btn-primary" onClick={checkNow} disabled={busy}>
          {busy ? "جارٍ الفحص…" : "فحص فوري"}
        </button>
      </header>

      {health.error && <ErrorBanner message={`/health: ${health.error}`} onRetry={checkNow} />}
      {overview.error && <ErrorBanner message={`/admin/overview: ${overview.error}`} onRetry={checkNow} />}

      <div className="grid grid-3">
        <div className="card status-card">
          <div className="stat-label">الـ API</div>
          {apiUp ? <StatusPill tone="ok">يعمل</StatusPill> : <StatusPill tone="bad">لا يستجيب</StatusPill>}
        </div>
        <div className="card status-card">
          <div className="stat-label">PostgreSQL</div>
          {!h ? <StatusPill tone="muted">غير معروف</StatusPill>
            : dbOk ? <StatusPill tone="ok">متصلة</StatusPill>
            : <StatusPill tone="bad">غير متاحة</StatusPill>}
        </div>
        <div className="card status-card">
          <div className="stat-label">WireGuard <code dir="ltr">{o?.wireguard.interface ?? "wg0"}</code></div>
          {!h && !o ? <StatusPill tone="muted">غير معروف</StatusPill>
            : wgOk ? <StatusPill tone="ok">تعمل</StatusPill>
            : <StatusPill tone="bad">غير متاحة</StatusPill>}
          {o?.wireguard.listen_port && (
            <div className="stat-hint" dir="ltr">UDP {o.wireguard.listen_port}</div>
          )}
        </div>
      </div>

      {!wgOk && (h || o) && (
        <div className="banner banner-warn">
          الـ API لا يستطيع قراءة <code>wg0</code>. تأكد أن <code>wg-quick@wg0</code> يعمل على السيرفر وأن حاوية
          الـ API تعمل بـ <code>network_mode: host</code>. للتشخيص الكامل: <code dir="ltr">sudo bash deploy/diagnose.sh</code>
        </div>
      )}

      <div className="grid grid-4">
        <StatCard
          label="السيرفرات"
          value={o?.servers?.total ?? "—"}
          hint={o?.servers && `${o.servers.active} نشط`}
        />
        <StatCard
          label="المستخدمون"
          value={o?.users?.total ?? "—"}
          hint={o?.users && `${o.users.peer_enabled} مفعّل على wg0`}
        />
        <StatCard
          label="متصلون الآن"
          value={o?.users?.online ?? "—"}
          hint={o && `handshake خلال ${o.online_threshold_seconds} ث · ${o.wireguard.peers_on_interface} peer على الواجهة`}
        />
        <StatCard
          label="البيانات"
          value={o ? formatBytes(o.traffic.rx_bytes + o.traffic.tx_bytes) : "—"}
          hint={o && (
            <span className="traffic">
              <span>↑ رفع {formatBytes(o.traffic.rx_bytes)}</span>
              <span>↓ تنزيل {formatBytes(o.traffic.tx_bytes)}</span>
            </span>
          )}
        />
      </div>

      {o?.wireguard.public_key && (
        <div className="card">
          <div className="stat-label">المفتاح العام للسيرفر (يجب أن يطابق PublicKey في ملفات العملاء)</div>
          <code className="mono-block" dir="ltr">{o.wireguard.public_key}</code>
        </div>
      )}
    </section>
  );
}
