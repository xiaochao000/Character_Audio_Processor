import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { WorkspaceProvider } from "./app/workspace";
import { WorkbenchLayout } from "./layouts/WorkbenchLayout";
import { NavigationPage } from "./pages/NavigationPage";
import { CharactersStagePage } from "./pages/stages/CharactersStagePage";
import { DownloadStagePage } from "./pages/stages/DownloadStagePage";
import { ExportStagePage } from "./pages/stages/ExportStagePage";
import { ProcessStagePage } from "./pages/stages/ProcessStagePage";
import { ReviewStagePage } from "./pages/stages/ReviewStagePage";

export default function App() {
  return (
    <WorkspaceProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<NavigationPage />} path="/" />
          <Route element={<WorkbenchLayout />} path="/workspace">
            <Route element={<Navigate replace to="/workspace/download" />} index />
            <Route element={<DownloadStagePage />} path="download" />
            <Route element={<ProcessStagePage />} path="process" />
            <Route element={<CharactersStagePage />} path="characters" />
            <Route element={<ReviewStagePage />} path="review" />
            <Route element={<ExportStagePage />} path="export" />
          </Route>
          <Route element={<Navigate replace to="/" />} path="*" />
        </Routes>
      </BrowserRouter>
    </WorkspaceProvider>
  );
}
