import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { hasRole } from "../../auth/session.js";
import { ADMIN_ROLE } from "../../utils/adminUsers.js";
import { ADMIN_MENUS, adminMenuFromPath } from "../../utils/adminRoute.js";
import AdminUsers from "../components/AdminUsers.jsx";
import AdminMembers from "../components/AdminMembers.jsx"; // [추가] 회원 목록
import AdminAudit from "../components/AdminAudit.jsx"; // [추가] 작업 기록
import AdminMonitoring from "../components/AdminMonitoring.jsx"; // [추가] 모니터링(Grafana)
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
      <div className="admin-page">{/* [변경] 푸터를 화면 맨 아래에 두기 위한 감싸기 */}
        {header}
        <main className="admin-main">
          <p className="admin-denied">{t("admin.denied")}</p>
        </main>
      </div>
    );
  }

  return (
    <div className="admin-page">{/* [변경] 푸터를 화면 맨 아래에 두기 위한 감싸기 */}
      {header}
      <main className="admin-main">
        <div className="admin-layout">
          <aside className="admin-side">
            <h2>{t("admin.sideTitle")}</h2>
            {ADMIN_MENUS.map((key) => (
              <button
                key={key}
                type="button"
                className={`admin-menu ${menu === key ? "active" : ""}`}
                onClick={() => open(key)}
              >
                {t(`admin.menu.${key}`)}
              </button>
            ))}
          </aside>
          {menu === "users" && <AdminUsers />}
          {menu === "members" && <AdminMembers />} {/* [추가] */}
          {menu === "audit" && <AdminAudit />} {/* [추가] */}
          {menu === "monitoring" && <AdminMonitoring />} {/* [추가] */}
        </div>
        <Footer page="admin" showRestart={false} />
      </main>
    </div>
  );
}
