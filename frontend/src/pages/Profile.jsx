import { useState } from "react";
import "../styles/profile.css";
import MainLayout from "../layouts/MainLayout";
import { useAuth } from "../context/AuthContext";
import { useNavigate } from "react-router-dom";
import { validateNewPassword, passwordBytes } from "../utils/passwordValidation";
import { getApiError } from "../utils/apiError";
import { changePassword } from "../services/passwordService";
import {
    FaUserCircle,
    FaEnvelope,
    FaUser,
    FaLock,
    FaCheckCircle,
    FaShieldAlt,
    FaSignOutAlt,
    FaTachometerAlt,
    FaExchangeAlt,
} from "react-icons/fa";

function Profile() {

    const { user, logout } = useAuth();
    const navigate = useNavigate();

    const [currentPassword, setCurrentPassword] = useState("");
    const [newPassword, setNewPassword] = useState("");
    const [confirmPassword, setConfirmPassword] = useState("");

    const handlePasswordChange = async () => {

        if (!currentPassword) { alert("Enter your current password."); return; }
        if (passwordBytes(currentPassword) > 72) { alert("Current password must not exceed 72 UTF-8 bytes."); return; }
        const passwordError = validateNewPassword(newPassword);
        if (passwordError) { alert(passwordError); return; }
        if (newPassword !== confirmPassword) {
            alert("New passwords do not match.");
            return;
        }

        try {

            const response = await changePassword({
                current_password: currentPassword,
                new_password: newPassword,
            });

            alert(response.message);

            setCurrentPassword("");
            setNewPassword("");
            setConfirmPassword("");

        } catch (err) {

            alert(
                getApiError(err, "Failed to change password.")
            );

        }
    };

    if (!user) {
        return (
            <MainLayout>
                <h4>Loading Profile...</h4>
            </MainLayout>
        );
    }

    return (

        <MainLayout>

            <div className="mb-4">

                <h2 className="fw-bold">
                    My Profile
                </h2>

                <p className="text-muted">
                    Manage your account and security settings.
                </p>

            </div>

            <div className="row">

                {/* LEFT */}

                <div className="col-lg-4 mb-4">

                    <div className="card border-0 shadow rounded-4">

                        <div className="card-body text-center p-5">

                            <FaUserCircle
                                size={120}
                                className="text-primary mb-3"
                            />

                            <h3 className="fw-bold">

                                {user.username}

                            </h3>

                            <p className="text-muted">

                                MoneyMate User

                            </p>

                            <hr />

                            <div className="text-start">

                                <p>

                                    <FaUser className="me-2 text-primary"/>

                                    <strong>Username</strong>

                                    <br/>

                                    {user.username}

                                </p>

                                <p>

                                    <FaEnvelope className="me-2 text-danger"/>

                                    <strong>Email</strong>

                                    <br/>

                                    {user.email}

                                </p>

                                <p>

                                    <strong>User ID</strong>

                                    <br/>

                                    #{user.id}

                                </p>

                            </div>

                        </div>

                    </div>

                </div>

                {/* RIGHT */}

                <div className="col-lg-8">

                    <div className="card border-0 shadow rounded-4 mb-4">

                        <div className="card-body">

                            <h4 className="fw-bold mb-4">

                                <FaLock className="me-2"/>

                                Change Password

                            </h4>

                            <div className="mb-3">

                                <label className="form-label">

                                    Current Password

                                </label>

                                <input
                                    type="password"
                                    className="form-control"
                                    autoComplete="current-password"
                                    value={currentPassword}
                                    onChange={(e) =>
                                        setCurrentPassword(e.target.value)
                                    }
                                />

                            </div>

                            <div className="mb-3">

                                <label className="form-label">

                                    New Password

                                </label>

                                <input
                                    type="password"
                                    className="form-control"
                                    autoComplete="new-password"
                                    value={newPassword}
                                    onChange={(e) =>
                                        setNewPassword(e.target.value)
                                    }
                                />

                            </div>

                            <div className="mb-4">

                                <label className="form-label">

                                    Confirm Password

                                </label>

                                <input
                                    type="password"
                                    className="form-control"
                                    autoComplete="new-password"
                                    value={confirmPassword}
                                    onChange={(e) =>
                                        setConfirmPassword(e.target.value)
                                    }
                                />

                            </div>

                            <p className="small text-muted">New password: at least 8 characters, maximum 72 UTF-8 bytes.</p>
                            <button
                                className="btn btn-primary px-4"
                                onClick={handlePasswordChange}
                            >

                                <FaLock className="me-2"/>

                                Change Password

                            </button>

                        </div>

                    </div>

                    {/* STATUS */}

                    <div className="row mb-4">

                        <div className="col-md-4">

                            <div className="card border-0 shadow-sm rounded-4">

                                <div className="card-body text-center">

                                    <FaCheckCircle
                                        size={28}
                                        className="text-success mb-2"
                                    />

                                    <h6>Account</h6>

                                    <strong>Active</strong>

                                </div>

                            </div>

                        </div>

                        <div className="col-md-4">

                            <div className="card border-0 shadow-sm rounded-4">

                                <div className="card-body text-center">

                                    <FaShieldAlt
                                        size={28}
                                        className="text-primary mb-2"
                                    />

                                    <h6>Security</h6>

                                    <strong>JWT Protected</strong>

                                </div>

                            </div>

                        </div>

                        <div className="col-md-4">

                            <div className="card border-0 shadow-sm rounded-4">

                                <div className="card-body text-center">

                                    <FaUser
                                        size={28}
                                        className="text-warning mb-2"
                                    />

                                    <h6>Role</h6>

                                    <strong>User</strong>

                                </div>

                            </div>

                        </div>

                    </div>

                    {/* ACTION BUTTONS */}

                    <div className="card border-0 shadow rounded-4">

                        <div className="card-body">

                            <h5 className="fw-bold mb-3">

                                Quick Actions

                            </h5>

                            <div className="row g-3">

                                <div className="col-md-4">

                                    <button
                                        className="btn btn-primary w-100"
                                        onClick={() =>
                                            navigate("/dashboard")
                                        }
                                    >

                                        <FaTachometerAlt className="me-2"/>

                                        Dashboard

                                    </button>

                                </div>

                                <div className="col-md-4">

                                    <button
                                        className="btn btn-success w-100"
                                        onClick={() =>
                                            navigate("/transactions")
                                        }
                                    >

                                        <FaExchangeAlt className="me-2"/>

                                        Transactions

                                    </button>

                                </div>

                                <div className="col-md-4">

                                    <button
                                        className="btn btn-danger w-100"
                                        onClick={logout}
                                    >

                                        <FaSignOutAlt className="me-2"/>

                                        Logout

                                    </button>

                                </div>

                            </div>

                        </div>

                    </div>

                </div>

            </div>

        </MainLayout>

    );
}

export default Profile;