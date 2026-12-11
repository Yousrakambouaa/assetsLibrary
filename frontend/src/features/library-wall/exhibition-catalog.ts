import { createContext, useContext } from 'react';
import type { Category } from '@/types/api';

export interface ExhibitionCatalog {
  categories: Category[];
  counts: Map<string, number>;
  categoriesLoading: boolean;
  categoriesError: boolean;
  countsReady: boolean;
  countsLoading: boolean;
  countsError: boolean;
}

export const ExhibitionCatalogContext = createContext<ExhibitionCatalog>({
  categories: [],
  counts: new Map(),
  categoriesLoading: true,
  categoriesError: false,
  countsReady: false,
  countsLoading: true,
  countsError: false,
});

export function useExhibitionCatalog() {
  return useContext(ExhibitionCatalogContext);
}
