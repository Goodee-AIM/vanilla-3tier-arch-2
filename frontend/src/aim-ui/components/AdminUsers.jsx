import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import useAdminUsers from "../../hooks/useAdminUsers.js";
import { ADMIN_ROLE, ASSIGNABLE_ROLES, USER_ROLE, displayName, filterUsers } from "../../utils/adminUsers.js";

const ACTIONS = ["approve", "reject"];

export default function AdminUsers() {
  const { t, i18n } = useTranslation();
  const locale = i18n.resolvedLanguage?.startsWith("en") ? "en-US" : "ko-KR";
  const { users, loading, error, busyId, reload, run } = useAdminUsers();
  const [query, setQuery] = useState("");
  const [pending, setPending] = useState(null);
  const [selectedRole, setSelectedRole] = useState(USER_ROLE);
  const [message, setMessage] = useState("");
  const dialogRef = useRef(null);

  const rows = filterUsers(users, query);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (pending && !dialog.open) dialog.showModal();
    if (!pending && dialog.open) dialog.close();
  }, [pending]);

  useEffect(() => {
    if (!message) return undefined;
    const timer = setTimeout(() => setMessage(""), 3000);
    return () => clearTimeout(timer);
  }, [message]);

  const openConfirm = (action, user) => {
    setSelectedRole(USER_ROLE);
    setPending({ action, user });
  };

  const confirm = async () => {
    const { action, user } = pending;
    setPending(null);
    const ok = await run(action, user, selectedRole);
    if (ok) setMessage(t(`admin.done.${action}`, { username: user.username }));
  };

  const formatDate = (ts) => new Date(ts).toLocaleString(locale, {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  });

  return (
    <>
      <div className="admin-content">
        <div className="page-heading">
          <h1>{t("admin.menu.users")}</h1>
        </div>

        {message && <p className="request-message admin-message" role="status">{message}</p>}
        {error && <p className="request-message admin-error" role="alert">{t("admin.error", { message: error })}</p>}

        <section className="card admin-card">
          <div className="filters admin-filters">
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
                  <th>{t("admin.table.created")}</th>
                  <th className="admin-actions-head">{t("admin.table.actions")}</th>
                </tr>
              </thead>
              <tbody>
                {loading && users.length === 0 ? (
                  <tr><td colSpan={5} className="admin-empty">{t("common.loading")}</td></tr>
                ) : rows.length === 0 ? (
                  <tr><td colSpan={5} className="admin-empty">{t("admin.empty")}</td></tr>
                ) : rows.map((user) => (
                    <tr key={user.id}>
                      <td className="table-set">{user.username}</td>
                      <td>{displayName(user) || "-"}</td>
                      <td>
                        {user.email}
                        {!user.emailVerified && <span className="admin-tag warn">{t("admin.unverified")}</span>}
                      </td>
                      <td className="row-time">{formatDate(user.createdTimestamp)}</td>
                      <td className="admin-actions">
                        {ACTIONS.map((action) => (
                          <button
                            key={action}
                            type="button"
                            className={`admin-button ${action === "approve" ? "primary" : ""} ${action === "reject" ? "danger" : ""}`}
                            disabled={busyId === user.id}
                            onClick={() => openConfirm(action, user)}
                          >
                            {t(`admin.actions.${action}`)}
                          </button>
                        ))}
                      </td>
                    </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <dialog ref={dialogRef} className="admin-dialog" onClose={() => setPending(null)}>
        {pending && (
          <>
            <div className="modal-head">
              <h2>{t(`admin.confirm.${pending.action}`)}</h2>
            </div>
            <p>{pending.user.username}</p>
            {pending.action === "reject" && <p className="admin-note">{t("admin.rejectNote")}</p>}
            {pending.action === "approve" && (
              <fieldset className="admin-role-picker">
                <legend>{t("admin.role")}</legend>
                {ASSIGNABLE_ROLES.map((role) => (
                  <label key={role} className={selectedRole === role ? "selected" : ""}>
                    <input
                      type="radio"
                      name="admin-role"
                      value={role}
                      checked={selectedRole === role}
                      onChange={() => setSelectedRole(role)}
                    />
                    <b>{role}</b>
                    <span>{t(`admin.roleName.${role === ADMIN_ROLE ? "admin" : "user"}`)}</span>
                  </label>
                ))}
              </fieldset>
            )}
            <div className="admin-dialog-actions">
              <button type="button" className="admin-button" onClick={() => setPending(null)}>{t("admin.cancel")}</button>
              <button
                type="button"
                className={`admin-button ${pending.action === "reject" ? "danger" : "primary"}`}
                onClick={confirm}
              >
                {t("admin.ok")}
              </button>
            </div>
          </>
        )}
      </dialog>
    </>
  );
}
