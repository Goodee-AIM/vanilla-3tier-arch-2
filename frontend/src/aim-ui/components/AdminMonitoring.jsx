// [추가] 모니터링: Grafana 대시보드(추론 모니터링, 배포 흐름)를 iframe으로 표시
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { GRAFANA } from "../../admin/grafanaConfig.js";
import { grafanaDashboardUrl } from "../../utils/grafana.js";

export default function AdminMonitoring() {
  const { t } = useTranslation();
  const [active, setActive] = useState(GRAFANA.dashboards[0].key);
  const board = GRAFANA.dashboards.find((d) => d.key === active) || GRAFANA.dashboards[0];
  const src = grafanaDashboardUrl({ ...GRAFANA, uid: board.uid });

  return (
    <div className="admin-content">
      <div className="page-heading">
        <h1>{t("admin.menu.monitoring")}</h1>
        {src && (
          <a className="button-link" href={src.replace("&kiosk", "")} target="_blank" rel="noreferrer">
            {t("admin.monitoring.open")}
          </a>
        )}
      </div>

      <section className="card admin-card">
        <div className="admin-tabs">
          {GRAFANA.dashboards.map((d) => (
            <button
              key={d.key}
              type="button"
              className={`admin-tab ${d.key === active ? "active" : ""}`}
              onClick={() => setActive(d.key)}
            >
              {t(`admin.monitoring.${d.key}`)}
            </button>
          ))}
        </div>
        {src ? (
          <iframe key={src} className="admin-grafana" src={src} title={t(`admin.monitoring.${board.key}`)} />
        ) : (
          <p className="admin-empty">{t("admin.monitoring.noUid")}</p>
        )}
      </section>
    </div>
  );
}
