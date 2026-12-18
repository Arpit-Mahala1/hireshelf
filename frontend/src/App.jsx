import { Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import ProtectedRoute from './components/ProtectedRoute';
import EmployerJobs from './pages/EmployerJobs';
import Home from './pages/Home';
import JobDetail from './pages/JobDetail';
import JobForm from './pages/JobForm';
import JobSearch from './pages/JobSearch';
import Login from './pages/Login';
import NotFound from './pages/NotFound';
import Profile from './pages/Profile';
import RankedCandidates from './pages/RankedCandidates';
import Register from './pages/Register';

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="login" element={<Login />} />
        <Route path="register" element={<Register />} />

        <Route element={<ProtectedRoute />}>
          <Route path="jobs/:id" element={<JobDetail />} />
        </Route>

        <Route element={<ProtectedRoute requiredRole="candidate" />}>
          <Route path="profile" element={<Profile />} />
          <Route path="jobs" element={<JobSearch />} />
        </Route>

        <Route path="employer" element={<ProtectedRoute requiredRole="employer" />}>
          <Route path="jobs" element={<EmployerJobs />} />
          <Route path="jobs/new" element={<JobForm />} />
          <Route path="jobs/:id/edit" element={<JobForm />} />
          <Route path="jobs/:id/candidates" element={<RankedCandidates />} />
        </Route>

        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
