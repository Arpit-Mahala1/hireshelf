import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Loading } from './Feedback';

export const homeFor = (user) => (user.role === 'employer' ? '/employer/jobs' : '/jobs');

/** Renders its child routes only for a signed-in user, optionally of one role. */
export default function ProtectedRoute({ requiredRole }) {
  const { user, restoring } = useAuth();
  const location = useLocation();

  if (restoring) return <Loading label="Checking your session" />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (requiredRole && user.role !== requiredRole) return <Navigate to={homeFor(user)} replace />;
  return <Outlet />;
}
