// [추가] 작업 기록: 관리자 승인·거절, 가입 신청, 사용자 활동
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { adminApi } from "../../admin/adminApi.js";
import { AUDIT_FILTERS, actorLabel, alertTarget, visibleRows } from "../../utils/auditLogs.js"; // [변경] 처리자 표시·나눠 보기
import { getSetName } from "../../utils/setDisplay.js"; // [추가] 알림 확인 대상의 Set 이름
import AuditDetailDialog from "./AuditDetailDialog.jsx"; // [추가] 업로드·추론 상세 팝업

export default function AdminAudit() {
  const { t, i18n } = useTranslation();
  const locale = i18n.resolvedLanguage?.startsWith("en") ? "en-US" : "ko-KR";
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actorType, setActorType] = useState(""); // [추가] 전체/관리자/사용자
  const [alerts, setAlerts] = useState([]); // [추가] 알림 확인 기록의 대상 표시용
  const [detailRow, setDetailRow] = useState(null); // [추가] 상세 팝업에 띄울 기록

  const fetchRows = useCallback(() => adminApi.listAudit(actorType).then( // [변경] 나눠 보기
    (list) => { setRows(list); setError(""); setLoading(false); },
    (err) => { setError(err.message || String(err)); setLoading(false); },
  ), [actorType]);

  const shown = visibleRows(rows, actorType); // [추가] "기타"는 [기타]를 고를 때만 표시

  const load = () => {
    setLoading(true);
    return fetchRows();
  };

  useEffect(() => { fetchRows(); }, [fetchRows]);

  // [추가] 알림 확인 기록이 있을 때만 알림 정보를 조회. 실패하면 번호만 표시
  const hasAlertRows = rows.some((row) => row.alertId);
  useEffect(() => {
    if (!hasAlertRows) return undefined;
    let alive = true;
    adminApi.listConfirmedAlerts().then((list) => { if (alive) setAlerts(list); }, () => {});
    return () => { alive = false; };
  }, [hasAlertRows, rows]);

  const targetText = (row) => {
    if (!row.alertId) return row.targetName || "-";
    const alert = alertTarget(row, alerts);
    if (!alert) return t("admin.audit.alertNumber", { id: row.alertId });
    return [getSetName(alert.set), t(`status.${alert.level}`, { defaultValue: alert.level }), alert.wear].filter(Boolean).join(" · ");
  };

  const formatDate = (iso) => (iso ? new Date(iso).toLocaleString(locale, {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
  }) : "-");

  const actionText = (row) => {
    const name = t(`admin.audit.action.${row.action.replace(".", "_")}`, { defaultValue: row.action });
    if (row.apiPath) return `${name} (${row.apiPath})`; // [추가] 기타 쓰기 API는 경로 표시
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
          {/* [추가] 전체 / 관리자 / 사용자 */}
          <select
            value={actorType}
            onChange={(event) => { setLoading(true); setActorType(event.target.value); }}
            aria-label={t("admin.audit.filter.label")}
          >
            {AUDIT_FILTERS.map((value) => (
              <option key={value || "all"} value={value}>{t(`admin.audit.filter.${value || "all"}`)}</option>
            ))}
          </select>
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
                <th>{t("admin.audit.table.result")}</th>{/* [변경] 출발지 열은 숨김. 기록(source_ip)은 DB에 그대로 있음 */}
              </tr>
            </thead>
            <tbody>
              {loading && rows.length === 0 ? (
                <tr><td colSpan={5} className="admin-empty">{t("common.loading")}</td></tr>
              ) : shown.length === 0 ? (
                <tr><td colSpan={5} className="admin-empty">{t("admin.audit.empty")}</td></tr>
              ) : shown.map((row) => (
                <tr key={row.id}>
                  <td className="row-time">{formatDate(row.createdAt)}</td>
                  <td title={actorLabel(row).title}>{actorLabel(row).text ?? t(actorLabel(row).key)}</td>{/* [변경] 사용자는 UUID 앞 8자리, 토큰 없으면 익명 */}
                  <td>{actionText(row)}</td>
                  <td className="table-set" title={row.targetTitle || (row.alertId ? t("admin.audit.alertNumber", { id: row.alertId }) : undefined)}>
                    {row.measurementId ? (
                      <button type="button" className="audit-detail-link" onClick={() => setDetailRow(row)} title={t("admin.audit.detail.open")}>
                        #{row.measurementId}
                      </button>
                    ) : targetText(row)}
                  </td>{/* [변경] 사용자 대상은 UUID 앞 8자리일 때 전체 표시, 업로드·추론은 번호를 누르면 상세 팝업 */}
                  <td>{t(`admin.audit.result.${row.result}`, { defaultValue: row.result })}</td>{/* [변경] 성공·실패·거부 모두 일반 글자(노란 배지 제거) */}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {detailRow && <AuditDetailDialog row={detailRow} formatDate={formatDate} onClose={() => setDetailRow(null)} />}{/* [추가] */}
    </div>
  );
}
