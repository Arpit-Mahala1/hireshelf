import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Loading } from './Feedback';

export const homeFor = (user) => (user.role === 'employer' ? '/employer/jobs' : '/jobs');

/** Renders its child routes only for a signed-in user, optionally of one role. */
export default function ProtectedRoute({ requiredRole }) {
  const { user, restoring, signedOut } = useAuth();
  const location = useLocation();

  if (restoring) return <Loading label="Checking your session" />;
  if (!user) {
    // Remember the page for people who have to sign in to see it, but not after signing out:
    // the next person to sign in on this browser may be someone else.
    const state = signedOut ? undefined : { from: location.pathname };
    return <Navigate to="/login" replace state={state} />;
  }
  if (requiredRole && user.role !== requiredRole) return <Navigate to={homeFor(user)} replace />;
  return <Outlet />;
}
