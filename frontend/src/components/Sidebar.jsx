import { NavLink } from "react-router-dom";

import {
    FaChartPie,
    FaExchangeAlt,
    FaFileImport,
    FaChartLine,
    FaUserCircle,
    FaSignOutAlt,
    FaWallet
} from "react-icons/fa";

function Sidebar(){

    return(

<div className="sidebar">

    <div className="logo">

        <FaWallet/>

        <span style={{marginLeft:"10px"}}>

            MoneyMate

        </span>

    </div>

    <NavLink
        to="/dashboard"
        className="nav-link"
    >
        <FaChartPie/>

        Dashboard

    </NavLink>

    <NavLink
        to="/transactions"
        className="nav-link"
    >
        <FaExchangeAlt/>

        Transactions

    </NavLink>

    <NavLink
        to="/import"
        className="nav-link"
    >
        <FaFileImport/>

        Import

    </NavLink>

    <NavLink
        to="/analytics"
        className="nav-link"
    >
        <FaChartLine/>

        Analytics

    </NavLink>

    <NavLink
        to="/profile"
        className="nav-link"
    >
        <FaUserCircle/>

        Profile

    </NavLink>

    <div className="sidebar-bottom">

        <button
            className="btn btn-danger w-100"
            onClick={()=>{
                localStorage.removeItem("finance_token");
                window.location="/login";
            }}
        >

            <FaSignOutAlt/>

            {" "}Logout

        </button>

    </div>

</div>

    );

}

export default Sidebar;