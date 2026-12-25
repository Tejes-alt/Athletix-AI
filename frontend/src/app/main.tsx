import { lazy } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Shell } from "../layouts/Shell";
import { Soon } from "../pages/Soon";
const Dashboard = lazy(() => import("../pages/Dashboard").then((m) => ({ default: m.Dashboard })));
const Coach = lazy(() => import("../pages/Coach").then((m) => ({ default: m.Coach })));
const Lab = lazy(() => import("../pages/Lab").then((m) => ({ default: m.Lab })));
const Compare = lazy(() => import("../pages/Compare").then((m) => ({ default: m.Compare })));
const Usage = lazy(() => import("../pages/Usage").then((m) => ({ default: m.Usage })));
const Knowledge = lazy(() => import("../pages/Knowledge").then((m) => ({ default: m.Knowledge })));
import { routes } from "./routes";
import "../styles/index.css";

const pages: Record<string, JSX.Element> = { "/lab": <Lab />, "/lab/new": <Lab />, "/lab/history": <Lab />, "/lab/compare": <Compare />, "/coach": <Coach />, "/usage": <Usage />, "/knowledge": <Knowledge /> };

createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<Dashboard />} />
        {routes.slice(1).map((r) => <Route key={r.path} path={r.path} element={pages[r.path] ?? <Soon key={r.path} title={r.label} />} />)}
        <Route path="*" element={<Soon title="Page not found" />} />
      </Route>
    </Routes>
  </BrowserRouter>
);
