// The features of every grid (TanStack Table 9) — the ones the grids use, listed (Table 9 bundles only what is
// declared; `stockFeatures` would add the unused cell selection / spanning, pinning and row selection: +16 kB on the
// first page) — with the row models the grid uses (filtered, sorted, grouped, expanded, paginated) and the built-in
// filter / sort / aggregation functions: the string names the columns and the global search use ('includesString',
// 'auto'…) resolve only once registered. One object for every table, so the column definitions and the tables agree
// on their type (types/table.ts): a method of a feature not listed here is a type error, not a surprise at run time.
import {
  aggregationFns,
  columnFilteringFeature,
  columnGroupingFeature,
  columnOrderingFeature,
  columnResizingFeature,
  columnSizingFeature,
  columnVisibilityFeature,
  createExpandedRowModel,
  createFilteredRowModel,
  createGroupedRowModel,
  createPaginatedRowModel,
  createSortedRowModel,
  filterFns,
  globalFilteringFeature,
  rowAggregationFeature,
  rowExpandingFeature,
  rowPaginationFeature,
  rowSortingFeature,
  sortFns,
  tableFeatures,
} from '@tanstack/react-table'

export const gridFeatures = tableFeatures({
  columnFilteringFeature,
  globalFilteringFeature,
  rowSortingFeature,
  columnGroupingFeature,
  rowAggregationFeature,
  rowExpandingFeature,
  rowPaginationFeature,
  columnVisibilityFeature,
  columnOrderingFeature,
  columnSizingFeature,
  columnResizingFeature,
  filteredRowModel: createFilteredRowModel(),
  sortedRowModel: createSortedRowModel(),
  groupedRowModel: createGroupedRowModel(),
  expandedRowModel: createExpandedRowModel(),
  paginatedRowModel: createPaginatedRowModel(),
  filterFns,
  sortFns,
  aggregationFns,
})

export type GridFeatures = typeof gridFeatures
