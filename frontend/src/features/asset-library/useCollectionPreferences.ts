import { useEffect, useState } from 'react';
import { notifyUser } from '@/components/ui/notifications';
import type { Asset } from '@/types/api';

const selectionKey = 'arca.collection.selection';
const viewKey = 'arca.collection.view';

function readSelection(): Map<string, string> {
  try {
    const stored: unknown = JSON.parse(sessionStorage.getItem(selectionKey) ?? '[]');
    if (Array.isArray(stored)) {
      return new Map(
        stored.filter(
          (entry): entry is [string, string] =>
            Array.isArray(entry) && typeof entry[0] === 'string' && typeof entry[1] === 'string',
        ),
      );
    }
  } catch {
    // Storage can be unavailable in private or embedded contexts.
  }
  return new Map();
}

export function useCollectionSelection() {
  const [selected, setSelected] = useState(readSelection);

  useEffect(() => {
    try {
      sessionStorage.setItem(selectionKey, JSON.stringify([...selected]));
    } catch {
      // Selection still works for the current mount.
    }
  }, [selected]);

  const change = (assets: Pick<Asset, 'id' | 'name'>[], nextValue?: boolean) => {
    const item = assets.length === 1 ? assets[0] : undefined;
    if (item) {
      const added = nextValue ?? !selected.has(item.id);
      notifyUser({
        tone: 'success',
        message: added ? `Selected ${item.name}.` : `Deselected ${item.name}.`,
      });
    }
    setSelected((current) => {
      const next = new Map(current);
      for (const asset of assets) {
        if (nextValue ?? !current.has(asset.id)) next.set(asset.id, asset.name);
        else next.delete(asset.id);
      }
      return next;
    });
  };

  const remove = (id: string) =>
    setSelected((current) => {
      const next = new Map(current);
      next.delete(id);
      return next;
    });

  return { selected, change, remove, clear: () => setSelected(new Map()) };
}

type CollectionView = 'grid' | 'list';

export function useCollectionView() {
  const [view, setView] = useState<CollectionView>(() => {
    try {
      return localStorage.getItem(viewKey) === 'list' ? 'list' : 'grid';
    } catch {
      return 'grid';
    }
  });

  const changeView = (next: CollectionView) => {
    setView(next);
    try {
      localStorage.setItem(viewKey, next);
    } catch {
      // The control still works without persistent storage.
    }
  };

  return [view, changeView] as const;
}
