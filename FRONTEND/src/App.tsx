import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from 'sonner';

import { AuthProvider, useAuth } from './context/AuthContext';
import { ClinicalErrorBoundary } from './components/ui/ClinicalErrorBoundary';

// Route-level code splitting for ultra-low initial JS parse latency
const LandingPage = lazy(() => import('./pages/LandingPage').then((m) => ({ default: m.LandingPage })));
const DoctorLogin = lazy(() => import('./pages/auth/DoctorLogin').then((m) => ({ default: m.DoctorLogin })));
const AdminLogin = lazy(() => import('./pages/auth/AdminLogin').then((m) => ({ default: m.AdminLogin })));
const DoctorRegister = lazy(() => import('./pages/auth/DoctorRegister').then((m) => ({ default: m.DoctorRegister })));
const ApplicationStatus = lazy(() =>
  import('./pages/auth/ApplicationStatus').then((m) => ({ default: m.ApplicationStatus }))
);
const ChangeTempPassword = lazy(() =>
  import('./pages/auth/ChangeTempPassword').then((m) => ({ default: m.ChangeTempPassword }))
);

// Admin Pages (loaded on demand)
const AdminOverview = lazy(() => import('./pages/admin/AdminOverview').then((m) => ({ default: m.AdminOverview })));
const AdminApplications = lazy(() =>
  import('./pages/admin/AdminApplications').then((m) => ({ default: m.AdminApplications }))
);
const AdminDoctors = lazy(() => import('./pages/admin/AdminDoctors').then((m) => ({ default: m.AdminDoctors })));
const AdminPatientsOversight = lazy(() =>
  import('./pages/admin/AdminPatientsOversight').then((m) => ({ default: m.AdminPatientsOversight }))
);
const AdminActivityMonitor = lazy(() =>
  import('./pages/admin/AdminActivityMonitor').then((m) => ({ default: m.AdminActivityMonitor }))
);
const AdminSecurityCenter = lazy(() =>
  import('./pages/admin/AdminSecurityCenter').then((m) => ({ default: m.AdminSecurityCenter }))
);
const AdminMessaging = lazy(() => import('./pages/admin/AdminMessaging').then((m) => ({ default: m.AdminMessaging })));
const AdminLLMTest = lazy(() => import('./pages/admin/AdminLLMTest').then((m) => ({ default: m.AdminLLMTest })));
const HospitalSettings = lazy(() =>
  import('./pages/admin/HospitalSettings').then((m) => ({ default: m.HospitalSettings }))
);

// Doctor Pages (loaded on demand)
const DoctorDashboard = lazy(() => import('./pages/doctor/DoctorDashboard').then((m) => ({ default: m.DoctorDashboard })));
const PatientList = lazy(() => import('./pages/doctor/PatientList').then((m) => ({ default: m.PatientList })));
const PatientCreateStepper = lazy(() =>
  import('./pages/doctor/PatientCreateStepper').then((m) => ({ default: m.PatientCreateStepper }))
);
const PatientWorkspace = lazy(() =>
  import('./pages/doctor/PatientWorkspace').then((m) => ({ default: m.PatientWorkspace }))
);
const DoctorMessages = lazy(() => import('./pages/doctor/DoctorMessages').then((m) => ({ default: m.DoctorMessages })));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30 * 1000,
      gcTime: 5 * 60 * 1000,
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

const RouteSuspenseFallback: React.FC = () => (
  <div className="min-h-screen clinical-aurora-bg flex flex-col items-center justify-center gap-3">
    <div className="w-7 h-7 border-2 border-cardinal border-t-transparent rounded-full animate-spin" />
    <span className="text-xs font-medium text-graphite-muted tracking-wide">Loading clinical interface...</span>
  </div>
);

const ProtectedDoctorRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="min-h-screen bg-snow flex items-center justify-center">
        <div className="w-6 h-6 border-2 border-cardinal border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }
  if (!user || user.role !== 'doctor') {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

const ProtectedAdminRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="min-h-screen bg-snow flex items-center justify-center">
        <div className="w-6 h-6 border-2 border-cardinal border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }
  if (!user || user.role !== 'admin') {
    return <Navigate to="/admin/login" replace />;
  }
  return <>{children}</>;
};

export function App() {
  return (
    <ClinicalErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <Suspense fallback={<RouteSuspenseFallback />}>
              <Routes>
            {/* Public Landing & Auth Routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<DoctorLogin />} />
            <Route path="/admin/login" element={<AdminLogin />} />
            <Route path="/register" element={<DoctorRegister />} />
            <Route path="/application-status" element={<ApplicationStatus />} />
            <Route path="/change-temp-password" element={<ChangeTempPassword />} />

            {/* Protected Doctor Routes */}
            <Route
              path="/doctor/dashboard"
              element={
                <ProtectedDoctorRoute>
                  <DoctorDashboard />
                </ProtectedDoctorRoute>
              }
            />
            <Route
              path="/doctor/patients"
              element={
                <ProtectedDoctorRoute>
                  <PatientList />
                </ProtectedDoctorRoute>
              }
            />
            <Route
              path="/doctor/new-patient"
              element={
                <ProtectedDoctorRoute>
                  <PatientCreateStepper />
                </ProtectedDoctorRoute>
              }
            />
            <Route
              path="/doctor/cases/:id"
              element={
                <ProtectedDoctorRoute>
                  <PatientWorkspace />
                </ProtectedDoctorRoute>
              }
            />
            <Route
              path="/doctor/messages"
              element={
                <ProtectedDoctorRoute>
                  <DoctorMessages />
                </ProtectedDoctorRoute>
              }
            />

            {/* Protected Admin Routes */}
            <Route
              path="/admin/overview"
              element={
                <ProtectedAdminRoute>
                  <AdminOverview />
                </ProtectedAdminRoute>
              }
            />
            <Route
              path="/admin/applications"
              element={
                <ProtectedAdminRoute>
                  <AdminApplications />
                </ProtectedAdminRoute>
              }
            />
            <Route
              path="/admin/doctors"
              element={
                <ProtectedAdminRoute>
                  <AdminDoctors />
                </ProtectedAdminRoute>
              }
            />
            <Route
              path="/admin/patients"
              element={
                <ProtectedAdminRoute>
                  <AdminPatientsOversight />
                </ProtectedAdminRoute>
              }
            />
            <Route
              path="/admin/activity"
              element={
                <ProtectedAdminRoute>
                  <AdminActivityMonitor />
                </ProtectedAdminRoute>
              }
            />
            <Route
              path="/admin/security"
              element={
                <ProtectedAdminRoute>
                  <AdminSecurityCenter />
                </ProtectedAdminRoute>
              }
            />
            <Route
              path="/admin/messaging"
              element={
                <ProtectedAdminRoute>
                  <AdminMessaging />
                </ProtectedAdminRoute>
              }
            />
            <Route
              path="/admin/llm-test"
              element={
                <ProtectedAdminRoute>
                  <AdminLLMTest />
                </ProtectedAdminRoute>
              }
            />
            <Route
              path="/admin/hospital-settings"
              element={
                <ProtectedAdminRoute>
                  <HospitalSettings />
                </ProtectedAdminRoute>
              }
            />

            {/* Fallback */}
              <Route path="*" element={<Navigate to="/login" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
        <Toaster
          position="top-right"
          toastOptions={{
            duration: 4000,
            style: {
              background: '#FFFFFF',
              color: '#25272D',
              border: '1px solid #E6E6E9',
              borderRadius: '6px',
              fontSize: '13px',
              fontFamily: '"Public Sans", sans-serif',
            },
          }}
        />
        </AuthProvider>
      </QueryClientProvider>
    </ClinicalErrorBoundary>
  );
}

export default App;
