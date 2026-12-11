import { fireEvent, render, screen, within } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import {
  Button,
  EmptyState,
  ErrorState,
  IconButton,
  LoadingIndicator,
  SearchInput,
  Tooltip,
} from '@/components/ui';

describe('buttons', () => {
  it('uses safe button semantics and supports native interactions', () => {
    const click = vi.fn();
    render(<Button onClick={click}>Make something</Button>);
    const button = screen.getByRole('button', { name: 'Make something' });
    expect(button).toHaveAttribute('type', 'button');
    fireEvent.click(button);
    expect(click).toHaveBeenCalledOnce();
  });
  it('blocks disabled and busy activation with understandable labels', () => {
    const click = vi.fn();
    render(
      <>
        <Button disabled onClick={click}>
          Not yet
        </Button>
        <Button busy onClick={click}>
          Gathering…
        </Button>
      </>,
    );
    for (const button of screen.getAllByRole('button')) {
      expect(button).toBeDisabled();
      fireEvent.click(button);
    }
    expect(click).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Gathering…' })).toHaveAttribute('aria-busy', 'true');
  });
  it('requires a named icon control and preserves toggle semantics', () => {
    render(
      <IconButton label="Save this study" aria-pressed={true}>
        <svg aria-hidden="true" />
      </IconButton>,
    );
    expect(screen.getByRole('button', { name: 'Save this study' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });
});

function SearchExample({ error }: { error?: string }) {
  const [value, setValue] = useState('');
  return (
    <SearchInput
      label="Search the studio"
      value={value}
      onValueChange={setValue}
      hint="A little inspiration"
      error={error}
    />
  );
}

describe('search input', () => {
  it('has a real label, a description and controlled value', () => {
    render(<SearchExample />);
    const input = screen.getByRole('searchbox', { name: 'Search the studio' });
    expect(input).toHaveAccessibleDescription('A little inspiration');
    fireEvent.change(input, { target: { value: 'a happy accident' } });
    expect(input).toHaveValue('a happy accident');
  });
  it('clears from its named button and restores input focus', () => {
    render(<SearchExample />);
    const input = screen.getByRole('searchbox');
    fireEvent.change(input, { target: { value: 'clay' } });
    fireEvent.click(screen.getByRole('button', { name: 'Clear search' }));
    expect(input).toHaveValue('');
    expect(input).toHaveFocus();
    expect(screen.queryByRole('button', { name: 'Clear search' })).not.toBeInTheDocument();
  });
  it('clears with Escape without sending that key to a containing overlay', () => {
    const parent = vi.fn();
    render(
      <div onKeyDown={parent}>
        <SearchExample />
      </div>,
    );
    const input = screen.getByRole('searchbox');
    fireEvent.change(input, { target: { value: 'clay' } });
    fireEvent.keyDown(input, { key: 'Escape' });
    expect(input).toHaveValue('');
    expect(parent).not.toHaveBeenCalled();
    fireEvent.keyDown(input, { key: 'Escape' });
    expect(parent).toHaveBeenCalledOnce();
  });
  it('associates error text and reports invalidity with text, not only color', () => {
    render(<SearchExample error="Please enter a shorter phrase." />);
    expect(screen.getByRole('searchbox')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByRole('searchbox')).toHaveAccessibleDescription(
      'Please enter a shorter phrase.',
    );
    expect(screen.getByRole('alert')).toHaveTextContent('Please enter a shorter phrase.');
  });
});

describe('tooltip', () => {
  it('opens on keyboard focus and dismisses with Escape', () => {
    render(
      <Tooltip content="Keep a good idea">
        <IconButton label="Save">
          <svg aria-hidden="true" />
        </IconButton>
      </Tooltip>,
    );
    const trigger = screen.getByRole('button', { name: 'Save' });
    fireEvent.focus(trigger);
    expect(screen.getByRole('tooltip')).toHaveTextContent('Keep a good idea');
    expect(trigger).toHaveAccessibleDescription('Keep a good idea');
    fireEvent.keyDown(trigger, { key: 'Escape' });
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });
  it('opens on hover, stays pointer-reachable and closes on departure', () => {
    render(
      <Tooltip content="Keep this">
        <button>Save</button>
      </Tooltip>,
    );
    const wrapper = screen.getByRole('button').parentElement!;
    fireEvent.mouseEnter(wrapper);
    expect(screen.getByRole('tooltip')).toBeInTheDocument();
    fireEvent.mouseLeave(wrapper);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });
  it('preserves an existing accessible description', () => {
    render(
      <>
        <p id="original">Original note.</p>
        <Tooltip content="A new note">
          <button aria-describedby="original">Save</button>
        </Tooltip>
      </>,
    );
    fireEvent.focus(screen.getByRole('button'));
    expect(screen.getByRole('button')).toHaveAccessibleDescription('Original note. A new note');
    fireEvent.blur(screen.getByRole('button'));
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });
});

describe('feedback', () => {
  it('keeps loading understandable without needing its animation', () => {
    render(<LoadingIndicator label="Gathering materials…" />);
    expect(screen.getByRole('status')).toHaveTextContent('Gathering materials…');
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });
  it('provides an optional empty-state action', () => {
    const action = vi.fn();
    render(<EmptyState action={{ label: 'Plant an idea', onClick: action }} />);
    const region = screen.getByRole('region', { name: 'A little room for possibility.' });
    fireEvent.click(within(region).getByRole('button', { name: 'Plant an idea' }));
    expect(action).toHaveBeenCalledOnce();
  });
  it('announces errors and supports an explicit retry action', () => {
    const retry = vi.fn();
    render(<ErrorState onRetry={retry} />);
    expect(screen.getByRole('alert')).toHaveTextContent('A small plot twist.');
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(retry).toHaveBeenCalledOnce();
  });
});
