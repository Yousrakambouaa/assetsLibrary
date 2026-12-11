import { fireEvent, render, screen, within } from '@testing-library/react';
import { useState } from 'react';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { Button, Drawer, Modal } from '@/components/ui';

const originalShow = HTMLDialogElement.prototype.showModal;
const originalClose = HTMLDialogElement.prototype.close;

beforeAll(() => {
  // jsdom has no top layer. Simulate only the native open flag, so our own
  // focus restoration, keyboard boundaries and scroll lock are still tested.
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute('open', '');
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute('open');
  };
});
afterAll(() => {
  HTMLDialogElement.prototype.showModal = originalShow;
  HTMLDialogElement.prototype.close = originalClose;
});

function Example({ drawer = false }: { drawer?: boolean }) {
  const [open, setOpen] = useState(false);
  const Component = drawer ? Drawer : Modal;
  return (
    <>
      <Button onClick={() => setOpen(true)}>Open study</Button>
      <Component
        open={open}
        onClose={() => setOpen(false)}
        title="A closer look"
        description="One good idea."
      >
        <p>Some useful details.</p>
        <Button onClick={() => setOpen(false)}>Keep this idea</Button>
      </Component>
    </>
  );
}

function open() {
  const opener = screen.getByRole('button', { name: 'Open study' });
  opener.focus();
  fireEvent.click(opener);
  return opener;
}

describe('modal and drawer foundations', () => {
  it.each([false, true])(
    'provides a named modal dialog and initial focus (drawer=%s)',
    (drawer) => {
      render(<Example drawer={drawer} />);
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
      open();
      const dialog = screen.getByRole('dialog', { name: 'A closer look' });
      expect(dialog).toHaveAttribute('aria-modal', 'true');
      expect(dialog).toHaveAccessibleDescription('One good idea.');
      expect(within(dialog).getByRole('heading', { name: 'A closer look' })).toHaveFocus();
    },
  );
  it.each([false, true])('closes with Escape and restores opener focus (drawer=%s)', (drawer) => {
    render(<Example drawer={drawer} />);
    const opener = open();
    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });
  it('keeps Tab and Shift+Tab within dialog boundaries', () => {
    render(<Example />);
    open();
    const dialog = screen.getByRole('dialog');
    const first = within(dialog).getByRole('button', { name: 'Close modal' });
    const last = within(dialog).getByRole('button', { name: 'Keep this idea' });
    fireEvent.keyDown(dialog, { key: 'Tab', shiftKey: true });
    expect(last).toHaveFocus();
    fireEvent.keyDown(last, { key: 'Tab' });
    expect(first).toHaveFocus();
    fireEvent.keyDown(first, { key: 'Tab', shiftKey: true });
    expect(last).toHaveFocus();
  });
  it('supports the native cancel event and an explicit close control', () => {
    render(<Example />);
    open();
    fireEvent(
      screen.getByRole('dialog'),
      new Event('cancel', { bubbles: false, cancelable: true }),
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    open();
    fireEvent.click(screen.getByRole('button', { name: 'Close modal' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
  it('does not close when its content is clicked', () => {
    render(<Example />);
    open();
    fireEvent.click(screen.getByText('Some useful details.'));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });
  it('locks body scrolling and restores its prior value on unmount', () => {
    document.body.style.overflow = 'auto';
    const view = render(<Example />);
    open();
    expect(document.body.style.overflow).toBe('hidden');
    view.unmount();
    expect(document.body.style.overflow).toBe('auto');
    document.body.style.overflow = '';
  });
  it('keeps scrolling locked until all open overlays release it', () => {
    const view = render(
      <>
        <Modal open onClose={() => {}} title="One">
          <p>One</p>
        </Modal>
        <Drawer open onClose={() => {}} title="Two">
          <p>Two</p>
        </Drawer>
      </>,
    );
    expect(document.body.style.overflow).toBe('hidden');
    view.rerender(
      <Modal open onClose={() => {}} title="One">
        <p>One</p>
      </Modal>,
    );
    expect(document.body.style.overflow).toBe('hidden');
    view.unmount();
    expect(document.body.style.overflow).not.toBe('hidden');
  });
});
