import { FaUserCircle } from "react-icons/fa";
import { useAuth } from "../context/AuthContext";

function Navbar() {

    const { user, logout } = useAuth();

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