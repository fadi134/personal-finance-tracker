import { lazy, Suspense } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import Login from "./pages/Login";
import Register from "./pages/Register";
import { AuthProvider } from "./context/AuthContext";
import ProtectedRoute from "./components/ProtectedRoute";
import FinancialAssistant from "./components/FinancialAssistant";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Transactions = lazy(() => import("./pages/Transactions"));
const Import = lazy(() => import("./pages/Import"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Profile = lazy(() => import("./pages/Profile"));
const ReviewCentre = lazy(() => import("./pages/ReviewCentre"));
const Budgets = lazy(() => import("./pages/Budgets"));
const Predictions = lazy(() => import("./pages/Predictions"));
const DigitalTwin = lazy(() => import("./pages/DigitalTwin"));

function App() {
    return (
        <BrowserRouter>
            <AuthProvider>
                <Suspense fallback={<div className="container py-5" role="status">Loading page…</div>}>
                    <Routes>
                        <Route path="/" element={<Login />} />
                        <Route path="/login" element={<Login />} />
                        <Route path="/register" element={<Register />} />
                        <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
                        <Route path="/transactions" element={<ProtectedRoute><Transactions /></ProtectedRoute>} />
                        <Route path="/review" element={<ProtectedRoute><ReviewCentre /></ProtectedRoute>} />
                        <Route path="/budgets" element={<ProtectedRoute><Budgets /></ProtectedRoute>} />
                        <Route path="/analytics" element={<ProtectedRoute><Analytics /></ProtectedRoute>} />
                        <Route path="/predictions" element={<ProtectedRoute><Predictions /></ProtectedRoute>} />
                        <Route path="/digital-twin" element={<ProtectedRoute><DigitalTwin /></ProtectedRoute>} />
                        <Route path="/import" element={<ProtectedRoute><Import /></ProtectedRoute>} />
                        <Route path="/profile" element={<ProtectedRoute><Profile /></ProtectedRoute>} />
                        <Route path="*" element={<Navigate to="/" replace />} />
                    </Routes>
                </Suspense>
                <FinancialAssistant />
            </AuthProvider>
        </BrowserRouter>
    );
}
export default App;
