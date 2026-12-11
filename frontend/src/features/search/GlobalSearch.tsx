import { Search } from 'lucide-react';
import { type RefObject, useState } from 'react';
import { useNavigate } from 'react-router';
import { Button, Modal, SearchInput } from '@/components/ui';

export function GlobalSearch({
  onClose,
  initialQuery,
  inputRef,
}: {
  onClose: () => void;
  initialQuery: string;
  inputRef: RefObject<HTMLInputElement | null>;
}) {
  const [query, setQuery] = useState(initialQuery);
  const [error, setError] = useState('');
  const navigate = useNavigate();
  return (
    <Modal
      open
      onClose={onClose}
      title="Find your next story."
      description="Search asset names and original paths across the Full Collection."
      initialFocusRef={inputRef}
    >
      <form
        className="global-search-form"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          const value = query.trim();
          if (value.length > 256) {
            setError('Keep your phrase to 256 characters or fewer.');
            return;
          }
          const parameters = new URLSearchParams();
          if (value) parameters.set('q', value);
          onClose();
          navigate({ pathname: '/assets', search: parameters.size ? `?${parameters}` : '' });
        }}
      >
        <SearchInput
          label="Search the library"
          value={query}
          onValueChange={(value) => {
            setQuery(value);
            setError('');
          }}
          inputRef={inputRef}
          clearOnEscape={false}
          maxLength={256}
          placeholder="A name, a path, a possibility…"
          error={error || undefined}
          hint="Press Enter to carry your phrase over. Escape closes this search."
        />
        <Button type="submit">
          <Search aria-hidden="true" size={18} />
          Search collection
        </Button>
      </form>
    </Modal>
  );
}
