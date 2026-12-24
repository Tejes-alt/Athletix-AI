import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Shell } from "../layouts/Shell";
import { Dashboard } from "../pages/Dashboard";
import { Coach } from "../pages/Coach";
import { Lab } from "../pages/Lab";
import { Usage } from "../pages/Usage";
import { routes } from "./routes";
import "../styles/index.css";

const Soon = ({ title }: { title: string }) => (
  <><h1 className="text-3xl font-bold">{title}</h1><p className="mt-3 text-slate-300">Coming soon. Nothing on this page works yet.</p></>
);

createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<Dashboard />} />
        {routes.slice(1).map((r) => <Route key={r.path} path={r.path} element={["/lab", "/lab/new", "/lab/history"].includes(r.path) ? <Lab /> : r.path === "/coach" ? <Coach /> : r.path === "/usage" ? <Usage /> : <Soon title={r.label} />} />)}
        <Route path="*" element={<Soon title="Page not found" />} />
      </Route>
    </Routes>
  </BrowserRouter>
);
