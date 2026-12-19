/** App shell — sidebar nav + topbar + page content.
 *
 *  Phase 1 ships the layout with placeholder pages so the next phases just
 *  fill them in.
 */
import { useEffect, useState } from "react";
import Dashboard from "./pages/Dashboard";
import Inventory from "./pages/Inventory";
import Purchases from "./pages/Purchases";
import Pulls from "./pages/Pulls";
import Watchlist from "./pages/Watchlist";
import Agent from "./pages/Agent";
import Settings from "./pages/Settings";
import { api } from "./api";

type PageKey =
  | "dashboard"
  | "inventory"
  | "purchases"
  | "pulls"
  | "watchlist"
  | "agent"
  | "settings";

interface NavEntry {
  key: PageKey;
  label: string;
  icon: string;
  group: "tracking" | "market" | "intelligence" | "system";
}

const NAV: NavEntry[] = [
  { key: "dashboard", label: "Dashboard", icon: "▦", group: "tracking" },
  { key: "inventory", label: "Inventory", icon: "▤", group: "tracking" },
  { key: "purchases", label: "Purchases", icon: "$", group: "tracking" },
  { key: "pulls", label: "Pulls", icon: "★", group: "tracking" },
  { key: "watchlist", label: "Watchlist", icon: "◎", group: "market" },
  { key: "agent", label: "Agent", icon: "◆", group: "intelligence" },
  { key: "settings", label: "Settings", icon: "⚙", group: "system" },
];

const GROUP_LABEL: Record<NavEntry["group"], string> = {
  tracking: "Collection",
  market: "Market",
  intelligence: "Intelligence",
  system: "System",
};

function pageComponent(key: PageKey) {
  switch (key) {
    case "dashboard": return <Dashboard />;
    case "inventory": return <Inventory />;
    case "purchases": return <Purchases />;
    case "pulls": return <Pulls />;
    case "watchlist": return <Watchlist />;
    case "agent": return <Agent />;
    case "settings": return <Settings />;
  }
}

type ConnState = "checking" | "ok" | "down";

export default function App() {
  const [page, setPage] = useState<PageKey>("dashboard");
  const [conn, setConn] = useState<ConnState>("checking");

  // Poll backend health every 5s for the sidebar status pill.
  useEffect(() => {
    let cancelled = false;
    async function check() {
      try {
        await api.health();
        if (!cancelled) setConn("ok");
      } catch {
        if (!cancelled) setConn("down");
      }
    }
    check();
    const t = setInterval(check, 5000);
    return () => {
      cancelled = true;
      clearInterval(t);
    };
  }, []);

  // Group entries for rendering.
  const groups = NAV.reduce<Record<string, NavEntry[]>>((acc, n) => {
    (acc[n.group] = acc[n.group] || []).push(n);
    return acc;
  }, {});

  const current = NAV.find((n) => n.key === page)!;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="dot" />
          <div>
            Pokemon Agent
            <small>v0.1 · phase 1</small>
          </div>
        </div>

        {Object.keys(groups).map((g) => (
          <div key={g}>
            <div className="section-label">{GROUP_LABEL[g as NavEntry["group"]]}</div>
            {groups[g].map((n) => (
              <div
                key={n.key}
                className={`nav-item ${page === n.key ? "active" : ""}`}
                onClick={() => setPage(n.key)}
              >
                <span className="icon">{n.icon}</span>
                <span>{n.label}</span>
              </div>
            ))}
          </div>
        ))}

        <div className="footer">
          <span
            className={`pulse ${conn === "ok" ? "" : conn === "down" ? "bad" : "warn"}`}
          />
          {conn === "ok" && "backend online"}
          {conn === "down" && "backend offline"}
          {conn === "checking" && "connecting…"}
        </div>
      </aside>

      <main className="main">
        <div className="topbar">
          <span className="title">{current.label}</span>
          <span className="sep">·</span>
          <span className="dim">phase 1 · skeleton</span>
        </div>
        <div className="page">{pageComponent(page)}</div>
      </main>
    </div>
  );
}
