// The landing page is mounted independently so it never starts dashboard polling.
import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import "./i18n";
import App from "./App.jsx";
import LandingPage from "./aim-ui/pages/LandingPage.jsx";
import { shouldRenderDashboard } from "./utils/entryRoute.js";
import { isAdminRoute } from "./utils/adminRoute.js";

// 관리자 화면은 /admin에서만 불러옵니다 (다른 화면 번들에 섞이지 않게).
const AdminPage = lazy(() => import("./aim-ui/pages/AdminPage.jsx"));
const showAdmin = isAdminRoute(window.location.pathname);
const showDashboard = shouldRenderDashboard(window.location.pathname, window.location.hash);

createRoot(document.getElementById("root")).render(
  <StrictMode>
    {showAdmin ? <Suspense fallback={null}><AdminPage /></Suspense> : showDashboard ? <App /> : <LandingPage />}
  </StrictMode>,
);
