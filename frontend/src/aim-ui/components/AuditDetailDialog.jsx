// [추가] 작업 기록 상세 팝업: 업로드·추론 한 건(파일 이름·크기, 요청 시각, 처리 상태, 판정 결과)
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { adminApi } from "../../admin/adminApi.js";
import { formatBytes, measurementState } from "../../utils/auditLogs.js";

export default function AuditDetailDialog({ row, formatDate, onClose }) {
  const { t } = useTranslation();
  const dialogRef = useRef(null);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  useEffect(() => {
    let alive = true;
    adminApi.getMeasurement(row.measurementId).then(
      (value) => { if (alive) setData(value); },
      (err) => { if (alive) setError(err.message || String(err)); },
    );
    return () => { alive = false; };
  }, [row.measurementId]);

  // 파일 이름은 기록 값, 없으면(예전 기록) DB 값. 크기는 기록에만 있음
  const file = (kind) => {
    const logged = row.files?.[kind];
    const name = logged?.name || data?.[`${kind}_name`] || "-";
    const size = formatBytes(logged?.size);
    return size ? `${name} (${size})` : name;
  };

  const predictions = data?.predictions || [];
  const latest = predictions[0];
  const state = data ? measurementState(data.status) : "";
  const wear = (value) => (typeof value === "number" ? `${value.toFixed(2)} µm` : "-");

  return (
    <dialog ref={dialogRef} className="admin-dialog audit-detail" onClose={onClose}>
      <div className="modal-head">
        <h2>{t("admin.audit.detail.title")}</h2>
      </div>
      {error ? (
        <p className="admin-note">{error === "HTTP 404" ? t("admin.audit.detail.notFound") : t("admin.error", { message: error })}</p>
      ) : !data ? (
        <p>{t("common.loading")}</p>
      ) : (
        <>
          <dl className="audit-detail-list">
            <dt>{t("admin.audit.detail.measurement")}</dt><dd>#{data.measurement_id}</dd>
            <dt>{t("admin.audit.detail.image")}</dt><dd>{file("image")}</dd>
            <dt>{t("admin.audit.detail.sensor")}</dt><dd>{file("sensor")}</dd>
            <dt>{t("admin.audit.detail.requestedAt")}</dt><dd>{formatDate(data.created_at)}</dd>
            <dt>{t("admin.audit.detail.state")}</dt>
            <dd>
              {state === "failed"
                ? <span className="admin-tag warn">{t("admin.audit.detail.stateName.failed")}</span>
                : t(`admin.audit.detail.stateName.${state}`)}
              {state === "failed" && data.error_message && <span className="audit-detail-sub">{data.error_message}</span>}
            </dd>
            <dt>{t("admin.audit.detail.result")}</dt>
            <dd>
              {latest ? (
                <>
                  <b>{t(`status.${latest.status}`, { defaultValue: latest.status })}</b>
                  {" · "}{t("admin.audit.detail.wear")} {wear(latest.predicted_wear_um)}
                  {latest.predicted_type && <>{" · "}{t(`wearType.${latest.predicted_type}`, { defaultValue: latest.predicted_type })}</>}
                  <span className="audit-detail-sub">{t("admin.audit.detail.model")} {latest.model_name} v{latest.model_version}</span>
                </>
              ) : t("admin.audit.detail.noResult")}
            </dd>
          </dl>
          {predictions.length > 1 && (
            <div className="audit-detail-history">
              <h3>{t("admin.audit.detail.history")}</h3>
              <ul>
                {predictions.map((item) => (
                  <li key={`${item.predicted_at}-${item.model_version}-${item.predicted_wear_um}`}>
                    <span>{formatDate(item.predicted_at)}</span>
                    <span>{t(`status.${item.status}`, { defaultValue: item.status })} · {wear(item.predicted_wear_um)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
      <div className="admin-dialog-actions">
        <button type="button" className="admin-button" onClick={() => dialogRef.current?.close()}>{t("admin.audit.detail.close")}</button>
      </div>
    </dialog>
  );
}
