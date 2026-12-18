// The landing page is mounted independently so it never starts dashboard polling.
import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import "./i18n";
import App from "./App.jsx";
import LandingPage from "./aim-ui/pages/LandingPage.jsx";
import { isLoginRoute, loginNext, shouldRenderDashboard } from "./utils/entryRoute.js";
import { isAdminRoute } from "./utils/adminRoute.js";
import { canLogin, getSession, initAuth, isAuthUnavailable, isPendingSession, login } from "./auth/session.js"; // [변경] isPendingSession, isAuthUnavailable 추가
import { entryAction } from "./auth/authConfig.js"; // [추가] 로그인 필수 판단

const AdminPage = lazy(() => import("./aim-ui/pages/AdminPage.jsx"));
const PendingPage = lazy(() => import("./aim-ui/pages/PendingPage.jsx")); // [추가] 승인 대기 화면
const AuthUnavailablePage = lazy(() => import("./aim-ui/pages/AuthUnavailablePage.jsx")); // [추가] 로그인 서버 연결 실패 안내

function render() {
  const showAdmin = isAdminRoute(window.location.pathname);
  const showDashboard = shouldRenderDashboard(window.location.pathname, window.location.hash);
  // [추가] 대시보드·관리자 화면은 로그인 필수: 비로그인이면 헤더 [로그인] 대신 바로 Keycloak 로그인 화면으로
  const action = entryAction({
    protectedPage: showAdmin || showDashboard,
    hasSession: Boolean(getSession()),
    canLogin: canLogin(),
    authUnavailable: isAuthUnavailable(),
  });
  if (action === "login") {
    login();
    return;
  }
  createRoot(document.getElementById("root")).render(
    <StrictMode>
      {/* [변경] 승인 대기 사용자는 대시보드 대신 승인 대기 화면 */}
      {action === "unavailable" ? <Suspense fallback={null}><AuthUnavailablePage /></Suspense>
        : showAdmin ? <Suspense fallback={null}><AdminPage /></Suspense>
        : showDashboard && isPendingSession() ? <Suspense fallback={null}><PendingPage /></Suspense>
        : showDashboard ? <App /> : <LandingPage />}
    </StrictMode>,
  );
}

// /login: 로그인돼 있으면 next로, 아니면 Keycloak 로그인 화면으로
function openLogin() {
  const next = loginNext(window.location.search);
  if (getSession() || !canLogin()) window.location.replace(next);
  else login(next);
}

initAuth().finally(() => (isLoginRoute(window.location.pathname) ? openLogin() : render()));
