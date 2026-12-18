// [추가] 승인 대기 화면. 1분마다(탭으로 돌아올 때도) 역할을 확인해 승인되면 대시보드로, 거절·만료면 안내
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { isPendingRoles } from "../../auth/authConfig.js";
import { logout, refreshSession } from "../../auth/session.js";
import { CHECK_INTERVAL_MS, nextStep } from "../../utils/pendingWatch.js";
import { Footer, Header } from "../components/shared";
import "../styles/global.css";
import "../styles/alerts.css";
import "../styles/integration.css";
import "../styles/admin.css";

export default function PendingPage() {
  const { t, i18n } = useTranslation();
  const locale = i18n.resolvedLanguage?.startsWith("en") ? "en-US" : "ko-KR";
  const [ended, setEnded] = useState(false);
  const [checkedAt, setCheckedAt] = useState(() => new Date());
  const failures = useRef(0);

  useEffect(() => {
    let stopped = false;

    const check = async () => {
      const result = await refreshSession();
      if (stopped) return;

      const step = nextStep(result, failures.current, isPendingRoles);
      failures.current = step.failures;
      setCheckedAt(new Date());

      if (step.action === "approved") window.location.reload();
      if (step.action === "ended") {
        stopped = true;
        setEnded(true);
      }
    };

    const runCheck = () => {
      check().catch(() => {
        console.warn("Pending approval session check failed.");
      });
    };

    const timer = setInterval(runCheck, CHECK_INTERVAL_MS);

    const onVisible = () => {
      if (document.visibilityState === "visible") {
        runCheck();
      }
    };

    document.addEventListener("visibilitychange", onVisible);

    return () => {
      stopped = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, []);

  return (
    <>
      <Header page="pending" />
      <main className="admin-main">
        <section className="card admin-card pending-card">
          <h1>{t(ended ? "pending.endedTitle" : "pending.title")}</h1>
          <p>{t(ended ? "pending.endedBody" : "pending.body")}</p>
          {!ended && (
            <p className="row-time">
              {t("pending.checkedAt", { time: checkedAt.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" }) })}
            </p>
          )}
          {ended && (
            <button type="button" className="admin-button" onClick={logout}>
              {t("admin.ok")}
            </button>
          )}
        </section>
        <Footer page="pending" showRestart={false} />
      </main>
    </>
  );
}
