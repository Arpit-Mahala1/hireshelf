import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useUnreadCount } from '../hooks/useUnreadCount';

function Navigation() {
  const { user, signOut } = useAuth();
  const { pathname } = useLocation();
  const unread = useUnreadCount(user?.id, pathname);

  if (!user) {
    return (
      <nav aria-label="Main" className="nav">
        <NavLink to="/login">Sign in</NavLink>
        <NavLink to="/register">Create account</NavLink>
      </nav>
    );
  }

  return (
    <nav aria-label="Main" className="nav">
      {user.role === 'candidate' ? (
        <>
          <NavLink to="/jobs">Find jobs</NavLink>
          <NavLink to="/applications">My applications</NavLink>
          <NavLink to="/profile">My profile</NavLink>
        </>
      ) : (
        <>
          <NavLink to="/employer/jobs" end>
            My jobs
          </NavLink>
          <NavLink to="/employer/jobs/new">Post a job</NavLink>
        </>
      )}
      <NavLink to="/messages">
        Messages{' '}
        {unread > 0 && (
          <span className="badge">
            {unread}
            <span className="visually-hidden"> unread</span>
          </span>
        )}
      </NavLink>
      <span className="nav-user">{user.email}</span>
      <button type="button" className="button button-link" onClick={signOut}>
        Sign out
      </button>
    </nav>
  );
}

export default function Layout() {
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="site-header">
        <div className="container header-inner">
          <Link to="/" className="brand">
            Hireshelf
          </Link>
          <Navigation />
        </div>
      </header>
      <main id="main" className="container page" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="container">
          Hireshelf is a portfolio project. Demo data is generated and does not describe real jobs
          or people.
        </div>
      </footer>
    </>
  );
}
