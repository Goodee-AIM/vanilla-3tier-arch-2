// [추가] 회원 목록: 관리자·일반·대기·거절됨(보기만, Keycloak에서 조회)
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { adminApi } from "../../admin/adminApi.js";
import { displayName } from "../../utils/adminUsers.js";
import { MEMBER_FILTERS, filterMembers } from "../../utils/adminMembers.js";

export default function AdminMembers() {
  const { t, i18n } = useTranslation();
  const locale = i18n.resolvedLanguage?.startsWith("en") ? "en-US" : "ko-KR";
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState("");

  const fetchRows = useCallback(() => adminApi.listMembers().then(
    (list) => { setUsers(list); setError(""); setLoading(false); },
    (err) => { setError(err.message || String(err)); setLoading(false); },
  ), []);

  useEffect(() => { fetchRows(); }, [fetchRows]);

  const reload = () => {
    setLoading(true);
    return fetchRows();
  };

  const rows = filterMembers(users, query, group);
  const formatDate = (ts) => (ts ? new Date(ts).toLocaleString(locale, {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  }) : "-");
  const roleText = (user) => (user.role === "aim-admin" ? t("admin.roleName.admin")
    : user.role === "aim-user" ? t("admin.roleName.user") : "-");

  return (
    <div className="admin-content">
      <div className="page-heading">
        <h1>{t("admin.menu.members")}</h1>
      </div>

      {error && <p className="request-message admin-error" role="alert">{t("admin.error", { message: error })}</p>}

      <section className="card admin-card">
        <div className="filters admin-filters">
          <select value={group} onChange={(event) => setGroup(event.target.value)} aria-label={t("admin.members.filter.label")}>
            {MEMBER_FILTERS.map((value) => (
              <option key={value || "all"} value={value}>{t(`admin.members.filter.${value || "all"}`)}</option>
            ))}
          </select>
          <input
            type="search"
            className="admin-search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t("admin.search")}
            aria-label={t("admin.search")}
          />
          <button type="button" className="button-link" onClick={reload} disabled={loading}>
            {t("admin.reload")}
          </button>
        </div>

        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{t("admin.table.username")}</th>
                <th>{t("admin.table.name")}</th>
                <th>{t("admin.table.email")}</th>
                <th>{t("admin.role")}</th>
                <th>{t("admin.members.status")}</th>
                <th>{t("admin.table.created")}</th>
              </tr>
            </thead>
            <tbody>
              {loading && users.length === 0 ? (
                <tr><td colSpan={6} className="admin-empty">{t("common.loading")}</td></tr>
              ) : rows.length === 0 ? (
                <tr><td colSpan={6} className="admin-empty">{t("admin.members.empty")}</td></tr>
              ) : rows.map((user) => (
                <tr key={user.id}>
                  <td className="table-set">{user.username}</td>
                  <td>{displayName(user) || "-"}</td>
                  <td>{user.email || "-"}</td>
                  <td>{roleText(user)}</td>
                  <td>{t(`admin.members.statusName.${user.status}`, { defaultValue: user.status })}</td>
                  <td className="row-time">{formatDate(user.createdTimestamp)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
