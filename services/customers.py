"""Customer name cleanup: one correct name per customer, aliases for the other spellings,
and the customer process (used by the sales report)."""
import difflib
from dataclasses import dataclass


def clean_name(name):
    return " ".join(str(name or "").split())


def norm(name):
    return clean_name(name).upper()


@dataclass
class Item:
    """One row the user has to confirm in the customer dialog."""
    raw: str               # name as it appears in the DBF
    suggestion: str        # pre-filled correct name
    known: bool            # True = already a customer in the database (shown highlighted, still editable)
    needs_process: bool    # True when the customer appears in the sales report


class CustomerIndex:
    def __init__(self, customers, aliases, history=None):
        """customers: [(id, name, process)], aliases: [(alias_name, customer_id)],
        history: [(name, process, date)] = the process each customer already has in saved sales rows"""
        self._by_norm = {norm(n): (cid, n, (p or "").strip()) for cid, n, p in customers}
        by_id = {cid: norm(n) for cid, n, _ in customers}
        self._alias = {}
        for alias, cid in aliases:
            if cid in by_id:
                self._alias[norm(alias)] = by_id[cid]
        # process already used in saved sales rows, filed under the customer's correct name
        # (oldest first, so the most recent sale wins)
        self._history = {}
        for name, process, _date in sorted(history or [], key=lambda h: (h[2] is not None, h[2])):
            canonical = self.canonical_for(name)
            self._history[norm(canonical or name)] = (process or "").strip()

    def canonical_for(self, raw):
        """Correct name for a raw name, or None if we have never seen it."""
        key = norm(raw)
        if not key:
            return None
        if key in self._by_norm:
            return self._by_norm[key][1]
        if key in self._alias:
            return self._by_norm[self._alias[key]][1]
        return None

    def process_for(self, name):
        """The customer's saved process: from the customer record, else from its saved sales rows
        (also works for a name that is not saved as a customer yet). Empty if never set."""
        canonical = self.canonical_for(name) or clean_name(name)
        entry = self._by_norm.get(norm(canonical))
        if entry and entry[2]:
            return entry[2]
        return self._history.get(norm(canonical), "")

    def names(self):
        return sorted((v[1] for v in self._by_norm.values()), key=str.upper)

    def suggest(self, raw):
        """Best guess of the correct name for an unknown raw name (empty if none is close)."""
        key = norm(raw)
        keys = list(self._by_norm)
        prefix = [k for k in keys if len(k) >= 5 and (key.startswith(k) or k.startswith(key))]
        if prefix:
            return self._by_norm[max(prefix, key=len)][1]
        close = difflib.get_close_matches(key, keys, n=1, cutoff=0.85)
        return self._by_norm[close[0]][1] if close else ""


def load_index(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT id, name, process FROM customers")
        customers = cur.fetchall()
        cur.execute("SELECT alias_name, customer_id FROM customer_aliases")
        aliases = cur.fetchall()
        cur.execute(
            "SELECT DISTINCT ON (UPPER(nm)) nm, process, dr_date FROM ("
            "  SELECT regexp_replace(TRIM(customer_name), '\\s+', ' ', 'g') AS nm, "
            "         TRIM(customer_process) AS process, dr_date, id "
            "    FROM sales_records "
            "   WHERE COALESCE(TRIM(customer_name), '') <> '' AND COALESCE(TRIM(customer_process), '') <> ''"
            ") x ORDER BY UPPER(nm), dr_date DESC NULLS LAST, id DESC")
        history = cur.fetchall()
    return CustomerIndex(customers, aliases, history)


def find_unresolved(all_names, sales_names, index):
    """Rows the user must confirm: unknown names, plus known sales customers without a process."""
    sales_keys = {norm(n) for n in sales_names}
    items, seen_raw, seen_canonical = [], set(), set()
    for raw in sorted({clean_name(n) for n in all_names if clean_name(n)}, key=str.upper):
        key = norm(raw)
        if key in seen_raw:
            continue
        seen_raw.add(key)
        needs_process = key in sales_keys
        canonical = index.canonical_for(raw)
        if canonical is None:
            items.append(Item(raw, index.suggest(raw) or raw, False, needs_process))
        elif needs_process and not index.process_for(canonical):
            ckey = norm(canonical)
            if ckey not in seen_canonical:
                seen_canonical.add(ckey)
                items.append(Item(raw, canonical, True, True))
    return items


def _find_customer(cur, name):
    """((id, name, process), how) for a customer called `name` or having it as an alias."""
    cur.execute("SELECT id, name, COALESCE(process, '') FROM customers WHERE UPPER(name) = UPPER(%s)",
                (name,))
    row = cur.fetchone()
    if row:
        return row, "name"
    cur.execute(
        "SELECT c.id, c.name, COALESCE(c.process, '') FROM customer_aliases a "
        "JOIN customers c ON c.id = a.customer_id WHERE UPPER(a.alias_name) = UPPER(%s)", (name,))
    row = cur.fetchone()
    return (row, "alias") if row else (None, None)


def save_decisions(conn, decisions):
    """decisions: [{'raw', 'canonical', 'process'}]. Saves them and commits.

    - new correct name            -> a new customer (or, if the raw name was itself a customer, that
                                     customer is renamed)
    - correct name already exists -> the raw name becomes an alias of it (and if the raw name was a
                                     separate customer, that customer is merged into it)
    """
    with conn.cursor() as cur:
        for d in decisions:
            raw = clean_name(d["raw"])
            typed = clean_name(d["canonical"])
            process = (d.get("process") or "").strip()

            cur.execute("SELECT id, name, COALESCE(process, '') FROM customers "
                        "WHERE UPPER(name) = UPPER(%s)", (raw,))
            raw_customer = cur.fetchone()          # the raw name is itself a customer
            target, _ = _find_customer(cur, typed)

            if target is None:
                if raw_customer:                   # edit: give the existing customer its new name
                    cur.execute("UPDATE customers SET name = %s WHERE id = %s", (typed, raw_customer[0]))
                    target_id = raw_customer[0]
                else:
                    cur.execute("INSERT INTO customers (name, process) VALUES (%s, %s) RETURNING id",
                                (typed, process or None))
                    target_id = cur.fetchone()[0]
            else:
                target_id = target[0]
                if raw_customer and raw_customer[0] != target_id:
                    # merge the old customer into the target: keep its process, move its aliases
                    if raw_customer[2]:
                        cur.execute("UPDATE customers SET process = %s "
                                    "WHERE id = %s AND COALESCE(TRIM(process), '') = ''",
                                    (raw_customer[2], target_id))
                    cur.execute("UPDATE customer_aliases SET customer_id = %s WHERE customer_id = %s",
                                (target_id, raw_customer[0]))
                    cur.execute("DELETE FROM customers WHERE id = %s", (raw_customer[0],))

            if process:
                cur.execute("UPDATE customers SET process = %s "
                            "WHERE id = %s AND COALESCE(TRIM(process), '') = ''", (process, target_id))

            # the raw spelling points to the correct customer (updates an older mapping if it changed)
            cur.execute("SELECT 1 FROM customers WHERE id = %s AND UPPER(name) = UPPER(%s)",
                        (target_id, raw))
            if cur.fetchone() is None:
                cur.execute(
                    "INSERT INTO customer_aliases (alias_name, customer_id) VALUES (%s, %s) "
                    "ON CONFLICT (UPPER(alias_name)) DO UPDATE SET customer_id = EXCLUDED.customer_id",
                    (raw, target_id))
    conn.commit()


def apply_names(results, index):
    """Make the customer names uniform in new AND saved rows, and fill the sales customer process.

    New rows take the process of their customer. Saved rows keep the process they were saved
    with and only get the customer's process when theirs is blank.
    """
    for result in results.values():
        for row in result.rows:
            canonical = index.canonical_for(row["customer_name"]) or row["customer_name"]
            row["customer_name"] = canonical
            if "customer_process" in row:
                row["customer_process"] = index.process_for(canonical)
        for row in result.existing_rows:
            canonical = index.canonical_for(row["customer_name"]) or row["customer_name"]
            row["customer_name"] = canonical
            if "customer_process" in row and not (row["customer_process"] or "").strip():
                row["customer_process"] = index.process_for(canonical)
