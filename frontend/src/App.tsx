import { useEffect, useState } from "react";
import { API_BASE_URL, getKeys, setKeys, type Keys } from "./api";
import { SignIn } from "./components/SignIn";
import { Dashboard } from "./pages/Dashboard";
import { Servers } from "./pages/Servers";
import { Users } from "./pages/Users";

const PAGES = {
  dashboard: { label: "النظرة العامة", icon: "◉" },
  servers: { label: "السيرفرات", icon: "▤" },
  users: { label: "العملاء والاتصالات", icon: "☰" },
} as const;
type Page = keyof typeof PAGES;

function pageFromHash(): Page {
  const h = window.location.hash.replace("#", "");
  return h in PAGES ? (h as Page) : "dashboard";
}

export function App() {
  const [keys, setKeysState] = useState<Keys | null>(getKeys());
  const [page, setPage] = useState<Page>(pageFromHash());

  useEffect(() => {
    const onHash = () => setPage(pageFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  if (!keys) return <SignIn onSignedIn={setKeysState} />;

  const signOut = () => {
    setKeys(null, false);
    setKeysState(null);
  };

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">◆</span> لوحة إدارة VPN
        </div>
        <nav>
          {(Object.keys(PAGES) as Page[]).map((p) => (
            <a key={p} href={`#${p}`} className={`nav-link ${page === p ? "active" : ""}`}
              aria-current={page === p ? "page" : undefined}>
              <span className="nav-icon" aria-hidden="true">{PAGES[p].icon}</span>
              {PAGES[p].label}
            </a>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="muted small">الـ API</div>
          <code className="small" dir="ltr">{API_BASE_URL}</code>
          <div className="muted small">
            مفتاح التزويد: {keys.provisioning ? "مُدخل" : "غير مُدخل"}
          </div>
          <button className="btn btn-block" onClick={signOut}>خروج ومسح المفاتيح</button>
        </div>
      </aside>
      <main className="content">
        {page === "dashboard" && <Dashboard />}
        {page === "servers" && <Servers />}
        {page === "users" && <Users />}
      </main>
    </div>
  );
}
