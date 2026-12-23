import { useState } from "react";
import { useAuth } from "../context/AuthContext";
import { NavLink } from "react-router-dom";
import { FaChartPie, FaExchangeAlt, FaFileImport, FaChartLine, FaUserCircle, FaSignOutAlt, FaWallet } from "react-icons/fa";

const links = [
    ["/dashboard", "Dashboard", FaChartPie],
    ["/transactions", "Transactions", FaExchangeAlt],
    ["/review", "Review Centre", FaExchangeAlt],
    ["/budgets", "Budgets", FaWallet],
    ["/import", "Import", FaFileImport],
    ["/analytics", "Analytics", FaChartLine],
    ["/predictions", "Expense Prediction", FaChartLine],
    ["/digital-twin", "Financial Digital Twin", FaWallet],
    ["/profile", "Profile", FaUserCircle],
];

export default function Sidebar() {
    const { logout } = useAuth();
    const [expanded, setExpanded] = useState(false);
    return (
        <aside className="sidebar">
            <NavLink to="/dashboard" className="app-brand"><span className="brand-mark"><FaWallet aria-hidden="true" /></span><span>MoneyMate <small>AI</small></span></NavLink>
            <button type="button" className="mobile-nav-toggle btn btn-outline-light" aria-expanded={expanded} aria-controls="main-navigation" onClick={() => setExpanded(v => !v)}>{expanded ? "Hide menu" : "Show menu"}</button>
            <nav id="main-navigation" className={`app-navigation ${expanded ? "is-expanded" : ""}`} aria-label="Main navigation">
                {links.map(([path, label, Icon]) => (
                    <NavLink key={path} to={path} className="nav-link" onClick={() => setExpanded(false)} end>
                        <Icon aria-hidden="true" /><span>{label}</span>
                    </NavLink>
                ))}
            </nav>
            <div className={`sidebar-bottom ${expanded ? "is-expanded" : ""}`}>
                <button type="button" className="btn btn-outline-danger w-100" onClick={logout}>
                    <FaSignOutAlt aria-hidden="true" /> Logout
                </button>
            </div>
        </aside>
    );
}
