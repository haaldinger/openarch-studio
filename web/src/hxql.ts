// Adds one condition to an HXQL query, keeping any ORDER BY and the meaning of an existing WHERE.
export function refineQuery(query: string, condition: string): string {
  const trimmed = query.trim().replace(/;$/, "").trim();
  const order = trimmed.search(/\bORDER\s+BY\b/i);
  const head = (order === -1 ? trimmed : trimmed.slice(0, order)).trim();
  const tail = order === -1 ? "" : ` ${trimmed.slice(order)}`;
  const where = head.match(/^(.*?\bWHERE\b)\s+(.*)$/is);
  const refined = where ? `${where[1]} (${where[2]}) AND ${condition}` : `${head} WHERE ${condition}`;
  return `${refined}${tail}`;
}
