import { Navigate, Route, Routes, Link } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { TABS } from "./types/tabs";
import { BankingAgentPage } from "./pages/BankingAgentPage";
import { TraceEvaluationPage } from "./pages/TraceEvaluationPage";
import { AnnotationPage } from "./pages/AnnotationPage";
import { AnnotationConsistencyPage } from "./pages/AnnotationConsistencyPage";
import { TestAgentStudioPage } from "./pages/TestAgentStudioPage";
import { LiveTestingPage } from "./pages/LiveTestingPage";
import { PreproductionPage } from "./pages/PreproductionPage";
import { ProductionMonitoringPage } from "./pages/ProductionMonitoringPage";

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

function renderTab(path: string) {
  if (path === "/banking-agent") return <BankingAgentPage />;
  if (path === "/trace-evaluation") return <TraceEvaluationPage />;
  if (path === "/annotation") return <AnnotationPage />;
  if (path === "/annotation-consistency") return <AnnotationConsistencyPage />;
  if (path === "/test-agent-studio") return <TestAgentStudioPage />;
  if (path === "/live-testing") return <LiveTestingPage />;
  if (path === "/pre-production") return <PreproductionPage />;
  if (path === "/production-monitoring") return <ProductionMonitoringPage />;
  return <NotFound />;
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/banking-agent" replace />} />
        {TABS.map((tab) => (
          <Route
            key={tab.path}
            path={tab.path.slice(1)}
            element={renderTab(tab.path)}
          />
        ))}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
