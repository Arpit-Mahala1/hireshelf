import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import SkillPicker, { resetSkillCatalogCache } from './SkillPicker';

vi.mock('../api/endpoints', () => ({
  reference: {
    skills: vi.fn().mockResolvedValue([
      { id: 1, name: 'Python' },
      { id: 2, name: 'PostgreSQL' },
      { id: 3, name: 'React' },
    ]),
  },
}));

function Harness({ initial = [], ...props }) {
  const [selected, setSelected] = useState(initial);
  return (
    <>
      <SkillPicker label="Skills" selected={selected} onChange={setSelected} {...props} />
      <output data-testid="value">{JSON.stringify(selected)}</output>
    </>
  );
}

describe('SkillPicker', () => {
  beforeEach(() => resetSkillCatalogCache());

  it('suggests matching skills, adds on click and removes again', async () => {
    render(<Harness />);
    const input = screen.getByLabelText('Skills');
    await userEvent.type(input, 'po');
    expect(await screen.findByRole('button', { name: 'Add PostgreSQL' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Add Python' })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Add PostgreSQL' }));
    expect(screen.getByTestId('value')).toHaveTextContent('"PostgreSQL"');
    expect(input).toHaveValue('');

    await userEvent.click(screen.getByRole('button', { name: 'Remove PostgreSQL' }));
    expect(screen.getByTestId('value')).toHaveTextContent('[]');
  });

  it('adds the first suggestion on Enter without submitting a form', async () => {
    const onSubmit = vi.fn((e) => e.preventDefault());
    render(
      <form onSubmit={onSubmit}>
        <Harness />
      </form>,
    );
    await userEvent.type(screen.getByLabelText('Skills'), 'rea');
    await screen.findByRole('button', { name: 'Add React' });
    await userEvent.keyboard('{Enter}');
    expect(screen.getByTestId('value')).toHaveTextContent('"React"');
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('does not offer skills that are already chosen or excluded', async () => {
    render(<Harness initial={[{ name: 'Python' }]} exclude={['React']} />);
    await userEvent.type(screen.getByLabelText('Skills'), 'p');
    await screen.findByRole('button', { name: 'Add PostgreSQL' });
    expect(screen.queryByRole('button', { name: 'Add Python' })).not.toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText('Skills'));
    await userEvent.type(screen.getByLabelText('Skills'), 'rea');
    expect(screen.queryByRole('button', { name: 'Add React' })).not.toBeInTheDocument();
  });

  it('says so when nothing matches', async () => {
    render(<Harness />);
    await userEvent.type(screen.getByLabelText('Skills'), 'zzz');
    expect(await screen.findByText(/No skill in the list matches/)).toBeInTheDocument();
  });

  it('records years per skill when asked to', async () => {
    render(<Harness withYears initial={[{ name: 'Python', years: '' }]} />);
    await userEvent.type(screen.getByLabelText('Years of Python'), '3');
    expect(screen.getByTestId('value')).toHaveTextContent('"years":"3"');
  });

  it('stops at the limit', async () => {
    render(<Harness max={1} initial={[{ name: 'Python' }]} />);
    expect(screen.getByLabelText('Skills')).toBeDisabled();
  });
});
