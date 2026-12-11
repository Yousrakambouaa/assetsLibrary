import { Bookmark, Menu, Search, Upload, X } from 'lucide-react';
import { type RefObject, useRef } from 'react';
import { NavLink } from 'react-router';
import { primaryLinks } from '@/app/route-definitions';
import { Wordmark } from '@/components/brand/Wordmark';
import { IconButton } from '@/components/ui';
import { buttonClasses } from '@/components/ui/button-styles';
import { useRouteDisclosure } from '@/hooks/useRouteDisclosure';

export function TopNavigation({
  onSearch,
  searchTriggerRef,
}: {
  onSearch: () => void;
  searchTriggerRef: RefObject<HTMLButtonElement | null>;
}) {
  const [expanded, setExpanded] = useRouteDisclosure();
  const menuRef = useRef<HTMLButtonElement>(null);

  return (
    <header
      className="app-header"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && expanded) {
          event.preventDefault();
          setExpanded(false);
          menuRef.current?.focus();
        }
      }}
    >
      <div className="app-header__bar">
        <NavLink to="/" end aria-label="ARCA! — Explore" className="app-home">
          <Wordmark />
        </NavLink>
        <nav aria-label="Primary navigation" className="desktop-navigation">
          {primaryLinks.map((link) => (
            <NavLink key={link.to} to={link.to} end={link.end} className="app-nav-link">
              {link.label}
            </NavLink>
          ))}
        </nav>
        <div className="app-header__actions">
          <button
            type="button"
            ref={searchTriggerRef}
            onClick={onSearch}
            className="app-search-trigger"
            aria-label="Search assets"
            aria-haspopup="dialog"
            aria-keyshortcuts="Control+k Meta+k"
          >
            <Search aria-hidden="true" size={19} />
            <span className="search-trigger-label">Search</span>
            <kbd aria-hidden="true">Ctrl / ⌘ K</kbd>
          </button>
          <NavLink
            to="/collections"
            className="arca-icon-button collection-link"
            aria-label="Saved collections"
          >
            <Bookmark aria-hidden="true" size={20} />
          </NavLink>
          <NavLink to="/workshop" className={buttonClasses('primary', 'workshop-link')}>
            <Upload aria-hidden="true" size={18} />
            <span>Workshop</span>
          </NavLink>
          <IconButton
            ref={menuRef}
            className="mobile-menu-toggle"
            label={expanded ? 'Close navigation' : 'Open navigation'}
            aria-controls="mobile-navigation"
            aria-expanded={expanded}
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? <X aria-hidden="true" size={21} /> : <Menu aria-hidden="true" size={21} />}
          </IconButton>
        </div>
      </div>
      <nav
        id="mobile-navigation"
        className="mobile-navigation"
        aria-label="Mobile navigation"
        hidden={!expanded}
      >
        {primaryLinks.map((link) => (
          <NavLink
            key={link.to}
            to={link.to}
            end={link.end}
            className="app-nav-link"
            onClick={() => setExpanded(false)}
          >
            {link.label}
          </NavLink>
        ))}
        <NavLink to="/collections" className="app-nav-link" onClick={() => setExpanded(false)}>
          Saved collections
        </NavLink>
        <NavLink to="/workshop" className="app-nav-link" onClick={() => setExpanded(false)}>
          Workshop
        </NavLink>
      </nav>
    </header>
  );
}
