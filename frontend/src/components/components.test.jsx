import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { sampleMatch } from '../test/utils';
import CandidateCard from './CandidateCard';
import ConfirmButton from './ConfirmButton';
import Field from './Field';
import MatchDetails from './MatchDetails';
import Pagination from './Pagination';
import ScoreBar from './ScoreBar';
import SkillList from './SkillList';

describe('ScoreBar', () => {
  it('exposes the score as a meter with a text value', () => {
    render(<ScoreBar score={82} />);
    const meter = screen.getByRole('meter', { name: 'Match score' });
    expect(meter).toHaveAttribute('aria-valuenow', '82');
    expect(meter).toHaveAttribute('aria-valuetext', '82 out of 100');
  });
});

describe('MatchDetails', () => {
  it('is collapsed until opened and lists reasons and the breakdown', async () => {
    render(<MatchDetails match={sampleMatch({ missing_required: ['Docker'] })} />);
    const details = screen.getByText('Why this score').closest('details');
    expect(details).not.toHaveAttribute('open');
    await userEvent.click(screen.getByText('Why this score'));
    expect(details).toHaveAttribute('open');
    expect(screen.getByText(/Matched 3 of 3 required skills/)).toBeInTheDocument();
    expect(screen.getByText('Missing required:')).toBeInTheDocument();
    const table = screen.getByRole('table');
    expect(within(table).getByRole('rowheader', { name: 'Required skills' })).toBeInTheDocument();
    const row = within(table).getByRole('row', { name: /Required skills/ });
    expect(within(row).getAllByText('55')).toHaveLength(2);
  });

  it('shows hostile text from the server as plain text', () => {
    const payload = '<img src=x onerror="alert(1)">';
    const { container } = render(<MatchDetails match={sampleMatch({ reasons: [payload] })} />);
    expect(screen.getByText(payload)).toBeInTheDocument();
    expect(container.querySelector('img')).toBeNull();
  });
});

describe('Pagination', () => {
  it('renders nothing for a single page', () => {
    const { container } = render(<Pagination page={1} totalPages={1} onChange={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('moves between pages and disables the ends', async () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <Pagination page={1} totalPages={3} total={25} onChange={onChange} />,
    );
    expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled();
    expect(screen.getByText(/Page 1 of 3 \(25 results\)/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(onChange).toHaveBeenCalledWith(2);
    rerender(<Pagination page={3} totalPages={3} onChange={onChange} />);
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
  });
});

describe('Field', () => {
  it('ties label, hint and error to the input', () => {
    render(
      <Field label="Email" hint="Work address" error="Enter your email address.">
        {(props) => <input {...props} />}
      </Field>,
    );
    const input = screen.getByLabelText('Email');
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(input).toHaveAccessibleDescription('Work address Enter your email address.');
  });
});

describe('SkillList', () => {
  it('marks matched skills in text as well as colour', () => {
    render(
      <SkillList
        label="Required skills"
        skills={[{ name: 'Python' }, { name: 'Go' }]}
        have={['python']}
      />,
    );
    expect(screen.getByText('(matched)', { exact: false })).toBeInTheDocument();
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
  });
});

describe('ConfirmButton', () => {
  it('asks before acting and can be cancelled', async () => {
    const onConfirm = vi.fn();
    render(
      <ConfirmButton
        label="Delete"
        question="Delete this job?"
        confirmLabel="Yes, delete"
        onConfirm={onConfirm}
      />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(onConfirm).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Delete' }));
    await userEvent.click(screen.getByRole('button', { name: 'Yes, delete' }));
    expect(onConfirm).toHaveBeenCalledOnce();
  });
});

describe('CandidateCard', () => {
  const candidate = (years) => ({
    id: 1,
    full_name: 'Asha Verma',
    total_experience_years: years,
    job_type_pref: 'either',
    skills: [],
    locations: [],
  });

  it.each([
    [1, '1 year of experience'],
    [0, '0 years of experience'],
    [4.5, '4.5 years of experience'],
  ])('writes %s years of experience correctly', (years, text) => {
    render(
      <ul>
        <CandidateCard candidate={candidate(years)} match={sampleMatch()} />
      </ul>,
    );
    expect(screen.getByText(new RegExp(`^${text}`))).toBeInTheDocument();
  });
});
