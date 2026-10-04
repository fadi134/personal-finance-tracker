import Sidebar from "../components/Sidebar";

function MainLayout({children}){

    return(

<>

<Sidebar/>

<div className="main-content">

    {children}

</div>

</>

    );

}

export default MainLayout;