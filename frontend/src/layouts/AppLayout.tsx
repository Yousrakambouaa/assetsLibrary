import { Component, Suspense, type ReactNode, useEffect, useRef } from 'react';
import { Link, matchPath, Outlet, useLocation } from 'react-router';
import { routeDefinitions } from '@/app/route-definitions';
import { TopNavigation } from '@/components/navigation/TopNavigation';
import { ErrorState, LoadingIndicator } from '@/components/ui';
import { NoticeCenter } from '@/components/ui/NoticeCenter';
import { GlobalSearch } from '@/features/search/GlobalSearch';
import { useRouteDisclosure } from '@/hooks/useRouteDisclosure';

class RouteBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <div className="route-pending">
        <ErrorState
          title="This page could not open."
          description="Try reopening the page or return to the library."
          onRetry={() => this.setState({ failed: false })}
        />
        <div className="control-row">
          <Link to="/assets">Back to Full Collection</Link>
          <Link to="/">Back to Explore</Link>
        </div>
      </div>
    ) : (
      this.props.children
    );
  }
}

export function AppLayout() {
  const location = useLocation();
  const [searchOpen, setSearchOpen] = useRouteDisclosure();
  const searchInputRef = useRef<HTMLInputElement>(null);
  const searchTriggerRef = useRef<HTMLButtonElement>(null);
  const mainRef = useRef<HTMLElement>(null);
  const initialLocation = useRef(true);
  const currentQuery = new URLSearchParams(location.search).get('q') || '';

  useEffect(() => {
    const route = routeDefinitions.find((route) =>
      matchPath({ path: route.path, end: true }, location.pathname),
    );
    document.title = `${route?.title || 'Off the map'} — ARCA!`;
    if (initialLocation.current) {
      initialLocation.current = false;
      return;
    }
    // Focus the destination without scrolling or transforming the future scene.
    mainRef.current?.focus({ preventScroll: true });
  }, [location.pathname, location.search, location.key]);

  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if (
        event.defaultPrevented ||
        event.repeat ||
        event.isComposing ||
        event.altKey ||
        !(event.ctrlKey || event.metaKey) ||
        event.key.toLowerCase() !== 'k'
      )
        return;
      // Don't stack a search dialog over an inspection/studio dialog.
      if (document.querySelector('dialog[open]') && !searchOpen) return;
      event.preventDefault();
      if (searchOpen) searchInputRef.current?.focus();
      else setSearchOpen(true);
    };
    document.addEventListener('keydown', shortcut);
    return () => document.removeEventListener('keydown', shortcut);
  }, [searchOpen, setSearchOpen]);

  return (
    <div className="app-shell">
      <a className="skip-link" href="#app-main">
        Skip to content
      </a>
      <TopNavigation onSearch={() => setSearchOpen(true)} searchTriggerRef={searchTriggerRef} />
      <main id="app-main" className="app-main" tabIndex={-1} ref={mainRef}>
        <RouteBoundary key={location.pathname}>
          <Suspense
            fallback={
              <div className="route-pending">
                <LoadingIndicator label="Opening this room…" />
              </div>
            }
          >
            <div
              className={location.pathname === '/' ? undefined : 'arca-route-enter'}
              key={location.pathname}
            >
              <Outlet />
            </div>
          </Suspense>
        </RouteBoundary>
      </main>
      <NoticeCenter />
      {searchOpen && (
        <GlobalSearch
          onClose={() => setSearchOpen(false)}
          initialQuery={currentQuery}
          inputRef={searchInputRef}
        />
      )}
    </div>
  );
}
