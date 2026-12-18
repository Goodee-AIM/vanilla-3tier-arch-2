// [추가] Keycloak 연결 실패 안내. 로그인 필수 화면이라 대시보드를 그대로 보여 주지 않음
import { useTranslation } from "react-i18next";
import { Footer, Header } from "../components/shared";
import "../styles/global.css";
import "../styles/alerts.css";
import "../styles/integration.css";
import "../styles/admin.css";

export default function AuthUnavailablePage() {
  const { t } = useTranslation();
  return (
    <>
      <Header page="pending" />
      <main className="admin-main">
        <section className="card admin-card pending-card">
          <h1>{t("authUnavailable.title")}</h1>
          <p>{t("authUnavailable.body")}</p>
          <button type="button" className="admin-button" onClick={() => window.location.reload()}>
            {t("authUnavailable.retry")}
          </button>
        </section>
        <Footer page="pending" showRestart={false} />
      </main>
    </>
  );
}
