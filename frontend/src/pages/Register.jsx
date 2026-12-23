import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { validateNewPassword } from "../utils/passwordValidation";
import { getApiError } from "../utils/apiError";
import { registerUser } from "../services/authService";

function Register() {
    const navigate = useNavigate();

    const [formData, setFormData] = useState({
        username: "",
        email: "",
        password: "",
    });

    const [loading, setLoading] = useState(false);
    const [message, setMessage] = useState("");
    const [error, setError] = useState("");

    const handleChange = (e) => {
        setFormData({
            ...formData,
            [e.target.name]: e.target.value,
        });
    };

    const handleSubmit = async (e) => {
        e.preventDefault();

        if (loading) return;
        if (formData.username.trim().length < 3) { setError("Username must contain at least 3 characters."); return; }
        const passwordError = validateNewPassword(formData.password);
        if (passwordError) { setError(passwordError); return; }
        setLoading(true);
        setError("");
        setMessage("");

        try {
            await registerUser(formData);

            setMessage("Registration successful!");

            setTimeout(() => {
                navigate("/");
            }, 1000);

        } catch (err) {

            setError(
                getApiError(err, "Registration failed")
            );
        }

        setLoading(false);
    };

    return (
        <div className="container d-flex justify-content-center align-items-center min-vh-100 py-4">

            <div className="card shadow p-4" style={{ width: "420px", maxWidth: "100%" }}>

                <h2 className="text-center mb-4">
                    Create Account
                </h2>

                {message && (
                    <div className="alert alert-success">
                        {message}
                    </div>
                )}

                {error && (
                    <div className="alert alert-danger">
                        {error}
                    </div>
                )}

                <form onSubmit={handleSubmit}>

                    <input
                        className="form-control mb-3"
                        placeholder="Username"
                        name="username"
                        minLength={3}
                        maxLength={50}
                        autoComplete="username"
                        value={formData.username}
                        onChange={handleChange}
                        required
                    />

                    <input
                        className="form-control mb-3"
                        placeholder="Email"
                        type="email"
                        name="email"
                        autoComplete="email"
                        value={formData.email}
                        onChange={handleChange}
                        required
                    />

                    <input
                        className="form-control mb-3"
                        placeholder="Password"
                        type="password"
                        name="password"
                        minLength={8}
                        autoComplete="new-password"
                        value={formData.password}
                        onChange={handleChange}
                        required
                    />

                    <p className="small text-muted">Password: at least 8 characters, maximum 72 UTF-8 bytes.</p>
                    <button
                        className="btn btn-success w-100"
                        disabled={loading}
                    >
                        {loading
                            ? "Creating Account..."
                            : "Register"}
                    </button>

                </form>

                <div className="text-center mt-3">
                    Already have an account?{" "}
                    <Link to="/">
                        Login
                    </Link>
                </div>

            </div>

        </div>
    );
}

export default Register;