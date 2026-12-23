import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { getApiError } from "../utils/apiError";


import { FaWallet, FaUser, FaLock } from "react-icons/fa";
import "../styles/login.css";

function Login() {
    const navigate = useNavigate();
    const { login } = useAuth();

    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    const handleSubmit = async (e) => {
        e.preventDefault();

        setLoading(true);
        setError("");

        try {
            await login(email, password);

            navigate("/dashboard", { replace: true });
        } catch (err) {
            

            setError(
                getApiError(err, "Login failed")
            );
        }

        setLoading(false);
    };

    return (

    <div className="login-page">

    <div className="login-container">

    <div className="row g-0 shadow-lg rounded-4 overflow-hidden">

    {/* LEFT */}

    <div className="col-lg-6 login-left d-none d-lg-flex">

    <div>

    <h1 className="display-5 fw-bold mb-4">

    <FaWallet className="me-2"/>

    MoneyMate

    </h1>

    <h4>

    Personal Finance Tracker

    </h4>

    <p className="mt-4">

    Track expenses, manage budgets, import bank statements,

    analyze spending habits and receive AI-powered financial insights.

    </p>

    <div className="mt-5">

    <div>✔ Expense Tracking</div>

    <div>✔ Bank Statement Import</div>

    <div>✔ Analytics Dashboard</div>

    <div>✔ AI Insights</div>

    </div>

    </div>

    </div>

    {/* RIGHT */}

    <div className="col-lg-6 bg-white p-5">

    <h2 className="fw-bold mb-2">

    Welcome Back 👋

    </h2>

    <p className="text-muted mb-4">

    Login to continue managing your finances.

    </p>

    <form onSubmit={handleSubmit}>
    {error && <div role="alert" className="alert alert-danger">{error}</div>}

    <div className="mb-3">

    <label className="form-label">

    Email

    </label>

    <div className="input-group">

    <span className="input-group-text">

    <FaUser/>

    </span>

    <input
    className="form-control"
    type="email"
    autoComplete="email"
    value={email}
    onChange={(e)=>setEmail(e.target.value)}
    required
    />

    </div>

    </div>

    <div className="mb-4">

    <label className="form-label">

    Password

    </label>

    <div className="input-group">

    <span className="input-group-text">

    <FaLock/>

    </span>

    <input
    type="password"
    autoComplete="current-password"
    className="form-control"
    value={password}
    onChange={(e)=>setPassword(e.target.value)}
    required
    />

    </div>

    </div>

    <button
    className="btn btn-primary w-100 py-2"
    type="submit"
    disabled={loading}
    >

    {loading ? "Signing in…" : "Login"}

    </button>

    <p className="text-center mt-4">

    Don't have an account?

    {" "}

    <Link to="/register">

    Register

    </Link>

    </p>

    </form>

    </div>

    </div>

    </div>

    </div>

    );

}

export default Login;