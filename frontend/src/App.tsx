import { Navigate, Route, Routes, Link } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { TABS } from "./types/tabs";
import { TabPlaceholder } from "./pages/TabPlaceholder";
import { BankingAgentPage } from "./pages/BankingAgentPage";
import { TraceEvaluationPage } from "./pages/TraceEvaluationPage";
import { AnnotationPage } from "./pages/AnnotationPage";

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

function renderTab(path: string, index: number) {
  if (path === "/banking-agent") return <BankingAgentPage />;
  if (path === "/trace-evaluation") return <TraceEvaluationPage />;
  if (path === "/annotation") return <AnnotationPage />;
  return <TabPlaceholder tab={TABS[index]} index={index} />;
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
            element={renderTab(tab.path, index)}
          />
        ))}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
