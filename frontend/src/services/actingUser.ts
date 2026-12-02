// Whether a call of an API connector's endpoint names the signed-in user to the server (the connector's
// acting-user header): the endpoint's own `acting_user` when it says yes or no, else the connector's
// `acting_user_all` — as the server decides it (APIConnector.acts_for_user). No React here.

/** Whether the endpoint's calls name the signed-in user. Nothing when the connector sends no header. */
export function endpointActs(acting: boolean | null | undefined, connectorAll: boolean, header: boolean = true): boolean {
  if (!header) return false
  return acting ?? connectorAll
}

/** What the endpoint keeps once its box is ticked or not: nothing when it says what the connector says
 *  (the connector's setting then decides), else its own yes / no. */
export function actingValue(checked: boolean, connectorAll: boolean): boolean | undefined {
  if (checked === connectorAll) return undefined
  return checked
}
