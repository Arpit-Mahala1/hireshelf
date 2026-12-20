export const formatDate = (iso) =>
  new Date(iso).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });

export const formatDateTime = (iso) =>
  new Date(iso).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });

/** How an application's status reads to the person who sent it. */
export const MY_STATUS = {
  applied: 'Sent, waiting for the employer',
  shortlisted: 'Shortlisted',
  rejected: 'Not selected',
  withdrawn: 'Withdrawn',
};

/** The same statuses as the employer sees them. */
export const APPLICANT_STATUS = {
  applied: 'New',
  shortlisted: 'Shortlisted',
  rejected: 'Rejected',
};
