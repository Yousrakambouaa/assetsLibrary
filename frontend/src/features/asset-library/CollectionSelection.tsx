import { useState } from 'react';
import { ConfirmAction } from '@/components/ui/ConfirmAction';
import { notifyUser } from '@/components/ui/notifications';
import { Button } from '@/components/ui';
import { ExportDialog } from '@/features/export/ExportDialog';
import type { AssetSearchItem } from '@/types/api';
import type { useCollectionSelection } from './useCollectionPreferences';

const reviewPageSize = 20;

export function CollectionSelection({
  items,
  selection,
  selectionType,
}: {
  items: Pick<AssetSearchItem, 'id' | 'name'>[];
  selection: ReturnType<typeof useCollectionSelection>;
  selectionType: 'logical' | 'physical';
}) {
  const [confirming, setConfirming] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [page, setPage] = useState(0);
  const count = selection.selected.size;
  const reviewingSelection = reviewing && count > 0;
  const lastPage = Math.max(0, Math.ceil(count / reviewPageSize) - 1);
  const reviewPage = Math.min(page, lastPage);
  const start = reviewPage * reviewPageSize;
  const allPageSelected =
    items.length > 0 && items.every((asset) => selection.selected.has(asset.id));

  return (
    <>
      <div className="collection-selection" aria-label="Asset selection">
        <Button
          variant="secondary"
          disabled={!items.length || allPageSelected}
          onClick={() => selection.change(items, true)}
        >
          Select current page
        </Button>
        <span aria-live="polite">{count.toLocaleString()} selected</span>
        <Button
          disabled={!count}
          onClick={() => setExporting(true)}
          aria-label={`Export ${count} selected assets`}
        >
          Export selected
        </Button>
        <Button
          variant="secondary"
          disabled={!count}
          aria-expanded={reviewingSelection}
          aria-controls="collection-selection-review"
          onClick={() => {
            setReviewing(!reviewing);
            setPage(0);
          }}
        >
          Review selection
        </Button>
        <Button variant="secondary" disabled={!count} onClick={() => setConfirming(true)}>
          Clear selection
        </Button>
      </div>
      <ConfirmAction
        open={confirming}
        title="Clear selected assets?"
        description="This clears your current selection."
        action="Clear selection"
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          selection.clear();
          setReviewing(false);
          setConfirming(false);
          notifyUser({ tone: 'success', message: 'Selection cleared.' });
        }}
      />
      <section
        id="collection-selection-review"
        className="collection-review"
        aria-label="Selected assets"
        hidden={!reviewingSelection}
      >
        {reviewingSelection && (
          <>
            <ul>
              {[...selection.selected].slice(start, start + reviewPageSize).map(([id, name]) => (
                <li key={id}>
                  <span>{name}</span>
                  <Button
                    variant="secondary"
                    aria-label={'Remove ' + name + ' from selection'}
                    onClick={() => {
                      selection.remove(id);
                      setPage(
                        Math.min(
                          reviewPage,
                          Math.max(0, Math.ceil((count - 1) / reviewPageSize) - 1),
                        ),
                      );
                    }}
                  >
                    Remove
                  </Button>
                </li>
              ))}
            </ul>
            {lastPage > 0 && (
              <nav className="collection-facet-pages" aria-label="Selection pages">
                <Button
                  variant="secondary"
                  disabled={reviewPage === 0}
                  onClick={() => setPage(reviewPage - 1)}
                >
                  Previous selected
                </Button>
                <span>
                  {start + 1}–{Math.min(start + reviewPageSize, count)} of {count.toLocaleString()}
                </span>
                <Button
                  variant="secondary"
                  disabled={reviewPage === lastPage}
                  onClick={() => setPage(reviewPage + 1)}
                >
                  Next selected
                </Button>
              </nav>
            )}
          </>
        )}
      </section>
      <ExportDialog
        open={exporting}
        onClose={() => setExporting(false)}
        selected={[...selection.selected]}
        selectionType={selectionType}
      />
    </>
  );
}
