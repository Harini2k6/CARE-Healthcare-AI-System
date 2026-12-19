import { Navigate, Route, Routes } from 'react-router-dom';

import AppLayout from './components/layout/AppLayout.jsx';
import DashboardPage from './pages/DashboardPage.jsx';
import HistoryPage from './pages/HistoryPage.jsx';
import ManualEntryPage from './pages/ManualEntryPage.jsx';
import ModelsPage from './pages/ModelsPage.jsx';

/*
 * The four Stitch pages. Their old file links map to routes:
 *   ../dashboard/Dashboard.html                   -> /
 *   ../manual-entry/ManualPatientDataEntry.html   -> /manual-entry
 *   ../models/Models.html                         -> /models
 *   ../history/History.html                       -> /history
 */
export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="manual-entry" element={<ManualEntryPage />} />
        <Route path="models" element={<ModelsPage />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
