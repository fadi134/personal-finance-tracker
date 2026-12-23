import Sidebar from "../components/Sidebar";
import { useAuth } from "../context/AuthContext";
import { Link } from "react-router-dom";

export default function MainLayout({ children }) {
    const { user } = useAuth();
    return (
        <div className="app-shell">
            <a className="visually-hidden-focusable app-skip" href="#main-content">Skip to content</a>
            <Sidebar />
            <div className="app-workspace">
                <header className="app-topbar">
                    <span className="app-topbar-label">Personal finance workspace</span>
                    <Link className="app-account" to="/profile">{user?.username || "My profile"}</Link>
                </header>
                <main id="main-content" className="main-content" tabIndex={-1}>{children}</main>
            </div>
        </div>
    );
}
