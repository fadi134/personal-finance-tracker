import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { FaUserCircle } from "react-icons/fa";
import { getCurrentUser } from "../services/authService";
import { removeToken } from "../utils/auth";

function Navbar() {

    const [user, setUser] = useState(null);

    const navigate = useNavigate();

    useEffect(() => {
        loadUser();
    }, []);

    const loadUser = async () => {
        try {
            const data = await getCurrentUser();
            setUser(data);
        } catch (err) {
            console.error(err);
        }
    };

    const logout = () => {
        removeToken();
        navigate("/");
    };

    return (
        <nav className="navbar navbar-light bg-white shadow-sm px-4">

            <h4 className="fw-bold">
                MoneyMate
            </h4>

            <div className="d-flex align-items-center">

                <FaUserCircle
                    size={40}
                    className="me-2 text-primary"
                />

                <div className="me-4">

                    <div className="fw-bold">
                        {user?.username}
                    </div>

                    <small className="text-muted">
                        {user?.email}
                    </small>

                </div>

                <button
                    className="btn btn-danger"
                    onClick={logout}
                >
                    Logout
                </button>

            </div>

        </nav>
    );
}

export default Navbar;