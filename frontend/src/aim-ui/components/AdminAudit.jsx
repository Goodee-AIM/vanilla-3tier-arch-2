// [추가] 작업 기록: 누가, 언제, 누구를 승인·거절했는지
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { adminApi } from "../../admin/adminApi.js";
import { sourceLabel } from "../../utils/auditLogs.js";

export default function AdminAudit() {
  const { t, i18n } = useTranslation();
  const locale = i18n.resolvedLanguage?.startsWith("en") ? "en-US" : "ko-KR";
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchRows = useCallback(() => adminApi.listAudit().then(
    (list) => { setRows(list); setError(""); setLoading(false); },
    (err) => { setError(err.message || String(err)); setLoading(false); },
  ), []);

  const load = () => {
    setLoading(true);
    return fetchRows();
  };

  useEffect(() => { fetchRows(); }, [fetchRows]);

  const formatDate = (iso) => (iso ? new Date(iso).toLocaleString(locale, {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
  }) : "-");

  const actionText = (row) => {
    const name = t(`admin.audit.action.${row.action.replace(".", "_")}`, { defaultValue: row.action });
    return row.role ? `${name} (${row.role})` : name;
  };

  return (
    <div className="admin-content">
      <div className="page-heading">
        <h1>{t("admin.menu.audit")}</h1>
      </div>

      {error && <p className="request-message admin-error" role="alert">{t("admin.error", { message: error })}</p>}

      <section className="card admin-card">
        <div className="filters admin-filters">
          <button type="button" className="button-link" onClick={load} disabled={loading}>
            {t("admin.reload")}
          </button>
        </div>

        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{t("admin.audit.table.time")}</th>
                <th>{t("admin.audit.table.actor")}</th>
                <th>{t("admin.audit.table.action")}</th>
                <th>{t("admin.audit.table.target")}</th>
                <th>{t("admin.audit.table.result")}</th>
                <th>{t("admin.audit.table.source")}</th>
              </tr>
            </thead>
            <tbody>
              {loading && rows.length === 0 ? (
                <tr><td colSpan={6} className="admin-empty">{t("common.loading")}</td></tr>
              ) : rows.length === 0 ? (
                <tr><td colSpan={6} className="admin-empty">{t("admin.audit.empty")}</td></tr>
              ) : rows.map((row) => (
                <tr key={row.id}>
                  <td className="row-time">{formatDate(row.createdAt)}</td>
                  <td>{row.actorType === "system" ? t("admin.audit.system") : row.actorName || "-"}</td>
                  <td>{actionText(row)}</td>
                  <td className="table-set">{row.targetName || "-"}</td>
                  <td>
                    {row.result === "success"
                      ? t("admin.audit.result.success")
                      : <span className="admin-tag warn">{t(`admin.audit.result.${row.result}`, { defaultValue: row.result })}</span>}
                  </td>
                  <td>{sourceLabel(row)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
