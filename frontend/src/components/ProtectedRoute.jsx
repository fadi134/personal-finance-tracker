import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
export default function ProtectedRoute({children}) {
    const {status, error, retry, logout} = useAuth();
    if (status === 'anonymous') return <Navigate to='/login' replace />;
    if (status === 'checking') return <div className='container py-5' role='status'>Verifying session…</div>;
    if (status === 'error') return <div className='container py-5'><div className='alert alert-danger' role='alert'>{error}</div><button className='btn btn-primary me-2' onClick={retry}>Retry</button><button className='btn btn-outline-secondary' onClick={logout}>Log out</button></div>;
    return children;
}
