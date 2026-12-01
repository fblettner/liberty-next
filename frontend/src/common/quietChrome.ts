// A grid drawn quietly (`sdk.Screen light`, a setting's screen): one toolbar line — the screen's own buttons and the
// search —, the grid's tools (run, rows read, views, filters, group, columns, export, the view switch) folded behind
// one "⋯" button, the "n rows · ms" line left out. Read by every DataTable and TableView inside, nested grids too.
import { createContext } from 'react'

export const QuietChromeContext = createContext(false)
