import { Navigate, Route, Routes, Link } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { TABS } from "./types/tabs";
import { TabPlaceholder } from "./pages/TabPlaceholder";
import { BankingAgentPage } from "./pages/BankingAgentPage";

export function NotFound() {
  return (
    <div className="state state--empty" role="status">
      <h1 className="state__title">Page not found</h1>
      <p>
        <Link to="/banking-agent">Return to the Banking Agent tab</Link>
      </p>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/banking-agent" replace />} />
        {TABS.map((tab, index) => (
          <Route
            key={tab.path}
            path={tab.path.slice(1)}
            element={tab.path === "/banking-agent" ? <BankingAgentPage /> : <TabPlaceholder tab={tab} index={index} />}
          />
        ))}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
