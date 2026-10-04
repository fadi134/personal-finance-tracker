import { useEffect, useState } from "react";
import "../styles/profile.css";
import MainLayout from "../layouts/MainLayout";
import { getProfile } from "../services/profileService";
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

    const [user, setUser] = useState(null);

    const [currentPassword, setCurrentPassword] = useState("");
    const [newPassword, setNewPassword] = useState("");
    const [confirmPassword, setConfirmPassword] = useState("");

    useEffect(() => {
        loadProfile();
    }, []);

    const loadProfile = async () => {
        try {
            const data = await getProfile();
            setUser(data);
        } catch (err) {
            console.error(err);
        }
    };

    const handlePasswordChange = async () => {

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
                err.response?.data?.detail ||
                "Failed to change password."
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
                                    value={confirmPassword}
                                    onChange={(e) =>
                                        setConfirmPassword(e.target.value)
                                    }
                                />

                            </div>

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
                                            window.location.href="/dashboard"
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
                                            window.location.href="/transactions"
                                        }
                                    >

                                        <FaExchangeAlt className="me-2"/>

                                        Transactions

                                    </button>

                                </div>

                                <div className="col-md-4">

                                    <button
                                        className="btn btn-danger w-100"
                                        onClick={() => {

                                            localStorage.removeItem("finance_token");

                                            window.location.href="/login";

                                        }}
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