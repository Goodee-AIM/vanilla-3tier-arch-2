// The landing page is mounted independently so it never starts dashboard polling.
import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import "./i18n";
import App from "./App.jsx";
import LandingPage from "./aim-ui/pages/LandingPage.jsx";
import { isLoginRoute, loginNext, shouldRenderDashboard } from "./utils/entryRoute.js";
import { isAdminRoute } from "./utils/adminRoute.js";
import { canLogin, getSession, initAuth, login } from "./auth/session.js";

const AdminPage = lazy(() => import("./aim-ui/pages/AdminPage.jsx"));

function render() {
  const showAdmin = isAdminRoute(window.location.pathname);
  const showDashboard = shouldRenderDashboard(window.location.pathname, window.location.hash);
  createRoot(document.getElementById("root")).render(
    <StrictMode>
      {showAdmin ? <Suspense fallback={null}><AdminPage /></Suspense> : showDashboard ? <App /> : <LandingPage />}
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
