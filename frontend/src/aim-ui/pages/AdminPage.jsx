import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { hasRole } from "../../auth/session.js";
import { ADMIN_ROLE } from "../../utils/adminUsers.js";
import { ADMIN_MENUS, ENABLED_ADMIN_MENUS, adminMenuFromPath } from "../../utils/adminRoute.js";
import AdminUsers from "../components/AdminUsers.jsx";
import { Footer, Header } from "../components/shared";
import "../styles/global.css";
import "../styles/alerts.css";
import "../styles/integration.css";
import "../styles/admin.css";

export default function AdminPage() {
  const { t } = useTranslation();
  const [menu, setMenu] = useState(() => adminMenuFromPath(window.location.pathname));

  useEffect(() => {
    const onPop = () => setMenu(adminMenuFromPath(window.location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const open = (next) => {
    window.history.pushState(null, "", `/admin/${next}`);
    setMenu(next);
  };

  const header = <Header page="admin" onDashboard={() => { window.location.href = "/dashboard"; }} />;

  if (!hasRole(ADMIN_ROLE)) {
    return (
      <>
        {header}
        <main className="admin-main">
          <p className="admin-denied">{t("admin.denied")}</p>
        </main>
      </>
    );
  }

  return (
    <>
      {header}
      <main className="admin-main">
        <div className="admin-layout">
          <aside className="admin-side">
            <h2>{t("admin.sideTitle")}</h2>
            {ADMIN_MENUS.map((key) => {
              const enabled = ENABLED_ADMIN_MENUS.includes(key);
              return (
                <button
                  key={key}
                  type="button"
                  className={`admin-menu ${menu === key ? "active" : ""}`}
                  disabled={!enabled}
                  onClick={() => open(key)}
                >
                  {t(`admin.menu.${key}`)}
                  {!enabled && <span className="admin-menu-soon">{t("admin.soon")}</span>}
                </button>
              );
            })}
          </aside>
          {menu === "users" && <AdminUsers />}
        </div>
        <Footer page="admin" showRestart={false} />
      </main>
    </>
  );
}
