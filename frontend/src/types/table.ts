// The grid's table types in the shape TanStack Table 8 had — `ColumnDef<Row>` — with Table 9's first type
// parameter (the features) fixed to the grid's (services/gridFeatures.ts). Import table types from here.
import type * as TT from '@tanstack/react-table'
import type { GridFeatures } from '../services/gridFeatures'

export type RowData = TT.RowData
export type ColumnDef<TData extends RowData, TValue = unknown> = TT.ColumnDef<GridFeatures, TData, TValue>
export type Column<TData extends RowData, TValue = unknown> = TT.Column<GridFeatures, TData, TValue>
export type Row<TData extends RowData> = TT.Row<GridFeatures, TData>
export type Cell<TData extends RowData, TValue = unknown> = TT.Cell<GridFeatures, TData, TValue>
export type Header<TData extends RowData, TValue = unknown> = TT.Header<GridFeatures, TData, TValue>
export type Table<TData extends RowData> = TT.Table<GridFeatures, TData>
export type CellContext<TData extends RowData, TValue = unknown> = TT.CellContext<GridFeatures, TData, TValue>
export type HeaderContext<TData extends RowData, TValue = unknown> = TT.HeaderContext<GridFeatures, TData, TValue>
export type FilterFn<TData extends RowData> = TT.FilterFn<GridFeatures, TData>

export type {
  ColumnFiltersState, ColumnOrderState, ExpandedState, GroupingState, PaginationState, SortingState,
} from '@tanstack/react-table'
/** Table 8's name for the column visibility state */
export type VisibilityState = TT.ColumnVisibilityState
