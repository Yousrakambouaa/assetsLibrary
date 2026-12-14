import { useRef } from 'react';
import { Button } from './Button';
import { Modal } from './Overlay';

export function ConfirmAction({
  open,
  title,
  description,
  action,
  onCancel,
  onConfirm,
}: {
  open: boolean;
  title: string;
  description: string;
  action: string;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const cancel = useRef<HTMLButtonElement>(null);
  if (!open) return null;
  return (
    <Modal open onClose={onCancel} title={title} description={description} initialFocusRef={cancel}>
      <div className="control-row">
        <Button ref={cancel} variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button onClick={onConfirm}>{action}</Button>
      </div>
    </Modal>
  );
}
