import { Link } from 'react-router-dom';
import { usePageTitle } from '../hooks/usePageTitle';

export default function NotFound() {
  usePageTitle('Page not found');
  return (
    <div className="state">
      <h1>Page not found</h1>
      <p>That address does not lead anywhere.</p>
      <Link to="/">Go to the home page</Link>
    </div>
  );
}
