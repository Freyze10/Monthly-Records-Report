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
    name_editable: bool    # False = already a known customer that only lacks a process
    needs_process: bool    # True when the customer appears in the sales report


class CustomerIndex:
    def __init__(self, customers, aliases):
        """customers: [(id, name, process)], aliases: [(alias_name, customer_id)]"""
        self._by_norm = {norm(n): (cid, n, (p or "").strip()) for cid, n, p in customers}
        by_id = {cid: norm(n) for cid, n, _ in customers}
        self._alias = {}
        for alias, cid in aliases:
            if cid in by_id:
                self._alias[norm(alias)] = by_id[cid]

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

    def process_for(self, canonical):
        entry = self._by_norm.get(norm(canonical))
        return entry[2] if entry else ""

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
    return CustomerIndex(customers, aliases)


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
            items.append(Item(raw, index.suggest(raw) or raw, True, needs_process))
        elif needs_process and not index.process_for(canonical):
            ckey = norm(canonical)
            if ckey not in seen_canonical:
                seen_canonical.add(ckey)
                items.append(Item(raw, canonical, False, True))
    return items


def save_decisions(conn, decisions):
    """decisions: [{'raw', 'canonical', 'process'}]. Creates customers/aliases and commits."""
    with conn.cursor() as cur:
        for d in decisions:
            canonical = clean_name(d["canonical"])
            process = (d.get("process") or "").strip()
            # a typed name that is really an existing alias/spelling resolves to the real customer
            cur.execute("SELECT id FROM customers WHERE UPPER(name) = UPPER(%s)", (canonical,))
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    "SELECT c.id FROM customer_aliases a JOIN customers c ON c.id = a.customer_id "
                    "WHERE UPPER(a.alias_name) = UPPER(%s)", (canonical,))
                row = cur.fetchone()
            if row is None:
                cur.execute("INSERT INTO customers (name, process) VALUES (%s, %s) RETURNING id",
                            (canonical, process or None))
                customer_id = cur.fetchone()[0]
            else:
                customer_id = row[0]
                if process:
                    cur.execute("UPDATE customers SET process = %s "
                                "WHERE id = %s AND COALESCE(TRIM(process), '') = ''",
                                (process, customer_id))
            raw = clean_name(d["raw"])
            cur.execute("SELECT 1 FROM customers WHERE id = %s AND UPPER(name) = UPPER(%s)",
                        (customer_id, raw))
            if cur.fetchone() is None:
                cur.execute("INSERT INTO customer_aliases (alias_name, customer_id) VALUES (%s, %s) "
                            "ON CONFLICT DO NOTHING", (raw, customer_id))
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
