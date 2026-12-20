import { Link } from 'react-router-dom';
import { homeFor } from '../components/ProtectedRoute';
import { useAuth } from '../context/AuthContext';
import { usePageTitle } from '../hooks/usePageTitle';

export default function Home() {
  const { user } = useAuth();
  usePageTitle('');

  return (
    <div className="prose">
      <h1>Jobs and internships, ranked by how well you fit</h1>
      <p>
        Candidates list their skills and experience. Employers post openings with the skills they
        need. Hireshelf scores every match from 0 to 100 and tells you why, so you can see what is
        missing instead of guessing.
      </p>
      {user ? (
        <p>
          <Link className="button button-primary" to={homeFor(user)}>
            {user.role === 'employer' ? 'Go to your jobs' : 'Find jobs'}
          </Link>
        </p>
      ) : (
        <p className="actions">
          <Link className="button button-primary" to="/register">
            Create an account
          </Link>
          <Link className="button" to="/login">
            Sign in
          </Link>
        </p>
      )}

      <h2>Applying and getting in touch</h2>
      <p>
        Candidates apply from the job page and follow the status of each application. Employers
        shortlist applicants and send messages inside Hireshelf, so nobody has to share an email
        address.
      </p>

      <h2>How the score works</h2>
      <p>The score is a weighted total out of 100:</p>
      <ul className="plain-list">
        <li>55 points for the required skills you have</li>
        <li>10 points for nice-to-have skills</li>
        <li>15 points for how well your experience fits the range</li>
        <li>10 points for location, 10 points for job type</li>
      </ul>
      <p>
        Every result has a &quot;Why this score&quot; section that shows the breakdown and lists
        what matched and what did not.
      </p>
    </div>
  );
}
