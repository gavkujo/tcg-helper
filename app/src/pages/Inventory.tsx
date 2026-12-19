/** Inventory page — Phase 2.
 *  Filter by state, see every item, take actions: Open (sealed) or Sell (any). */
import { useEffect, useState } from "react";
import {
  api,
  gradingApi,
  InventoryItem,
  InventoryState,
  PullInputItem,
  SaleCreateBody,
} from "../api";
import { centsToDisplay, parseCents } from "../utils/money";
import StateBadge from "../components/StateBadge";
import Modal from "../components/Modal";
import CardDetailModal from "../components/CardDetailModal";

const STATE_FILTERS: (InventoryState | "all")[] = [
  "all", "sealed", "opened", "raw", "submitted", "graded", "listed", "sold",
];

export default function Inventory() {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [filter, setFilter] = useState<InventoryState | "all">("all");
  const [error, setError] = useState<string | null>(null);

  const [opening, setOpening] = useState<InventoryItem | null>(null);
  const [selling, setSelling] = useState<InventoryItem | null>(null);
  const [chartUid, setChartUid] = useState<string | null>(null);
  const [submittingForGrade, setSubmittingForGrade] = useState<InventoryItem | null>(null);
  const [gradingItem, setGradingItem] = useState<InventoryItem | null>(null);

  async function refresh() {
    try {
      const list = await api.listInventory(
        filter === "all" ? undefined : { state: filter as InventoryState },
      );
      setItems(list);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  useEffect(() => { refresh(); /* eslint-disable-next-line */ }, [filter]);

  return (
    <>
      <div className="panel">
        <div className="panel-header">
          <span className="title">Inventory</span>
          <div className="chips">
            {STATE_FILTERS.map((f) => (
              <span
                key={f}
                className={`chip ${filter === f ? "active" : ""}`}
                onClick={() => setFilter(f)}
              >
                {f}
              </span>
            ))}
          </div>
        </div>
        {error && <div className="panel-body"><div className="form-error">{error}</div></div>}
        <div className="panel-body" style={{ padding: 0 }}>
          {items.length === 0 ? (
            <div className="empty">
              <h2>Empty</h2>
              <p>
                Inventory shows up automatically when you record a purchase
                or open a sealed product.
              </p>
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Kind</th>
                  <th>Item</th>
                  <th>Set</th>
                  <th>State</th>
                  <th>Acquired</th>
                  <th className="actions"></th>
                </tr>
              </thead>
              <tbody>
                {items.map((it) => (
                  <tr key={it.id}>
                    <td className="num dim">{it.id}</td>
                    <td className="dim">{it.kind}</td>
                    <td>{describe(it)}</td>
                    <td className="dim">
                      {it.set_name || <span className="faint">—</span>}
                    </td>
                    <td><StateBadge state={it.state} /></td>
                    <td className="num dim">
                      {it.acquired_at?.slice(0, 10) ?? "—"}
                    </td>
                    <td className="actions">
                      {it.kind !== "sealed" && it.card_name && (
                        <button
                          onClick={async () => {
                            try {
                              const params = new URLSearchParams();
                              params.set("card_name", it.card_name || "");
                              if (it.set_name) params.set("set_name", it.set_name);
                              if (it.card_number) params.set("card_number", it.card_number);
                              const r = await fetch(`http://127.0.0.1:8765/pricing/resolve?${params}`);
                              const data = await r.json();
                              if (data.uid) {
                                setChartUid(data.uid);
                              }
                              // If no uid found, could show candidates — skip for now
                            } catch {}
                          }}
                        >
                          Chart
                        </button>
                      )}
                      {it.kind === "sealed" && it.state === "sealed" && (
                        <button onClick={() => setOpening(it)}>Open</button>
                      )}
                      {it.state === "raw" && (
                        <button onClick={() => setSubmittingForGrade(it)}>Submit</button>
                      )}
                      {it.state === "submitted" && (
                        <button onClick={() => setGradingItem(it)}>Grade</button>
                      )}
                      {it.kind !== "sealed" && it.state !== "sold" && (
                        <button onClick={() => setSelling(it)}>Sell</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <OpenSealedModal
        item={opening}
        onClose={() => setOpening(null)}
        onDone={() => { setOpening(null); refresh(); }}
      />
      <SellItemModal
        item={selling}
        onClose={() => setSelling(null)}
        onDone={() => { setSelling(null); refresh(); }}
      />
      <CardDetailModal
        open={chartUid !== null}
        uid={chartUid}
        onClose={() => setChartUid(null)}
      />
      <SubmitForGradingModal
        item={submittingForGrade}
        onClose={() => setSubmittingForGrade(null)}
        onDone={() => { setSubmittingForGrade(null); refresh(); }}
      />
      <LogGradeModal
        item={gradingItem}
        onClose={() => setGradingItem(null)}
        onDone={() => { setGradingItem(null); refresh(); }}
      />
    </>
  );
}

function describe(it: InventoryItem): string {
  if (it.kind === "sealed") return it.product_name || "(sealed)";
  const parts = [
    it.card_name,
    it.card_number ? `#${it.card_number}` : null,
    it.rarity,
    it.grade ? `${it.grading_company || ""}${it.grade}` : null,
  ].filter(Boolean);
  return parts.join(" · ") || "(card)";
}

// ---------- Open sealed modal ----------

function OpenSealedModal({
  item,
  onClose,
  onDone,
}: {
  item: InventoryItem | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const [pulls, setPulls] = useState<PullInputItem[]>([emptyPull()]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Reset whenever a new item is selected.
  useEffect(() => {
    if (item) {
      setPulls([emptyPullForSet(item.set_name, item.set_code)]);
      setError(null);
    }
  }, [item]);

  function update(i: number, patch: Partial<PullInputItem>) {
    setPulls((arr) => arr.map((p, idx) => (idx === i ? { ...p, ...patch } : p)));
  }
  function add() {
    setPulls((arr) => [
      ...arr,
      emptyPullForSet(item?.set_name ?? null, item?.set_code ?? null),
    ]);
  }
  function remove(i: number) {
    setPulls((arr) => arr.filter((_, idx) => idx !== i));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!item) return;
    setError(null);

    const cleanPulls: PullInputItem[] = [];
    for (const p of pulls) {
      if (!p.card_name?.trim()) continue; // skip blank rows silently
      cleanPulls.push({
        card_name: p.card_name.trim(),
        set_name: p.set_name?.trim() || undefined,
        set_code: p.set_code?.trim() || undefined,
        card_number: p.card_number?.trim() || undefined,
        rarity: p.rarity?.trim() || undefined,
        estimated_value_cents_at_pull: p.estimated_value_cents_at_pull ?? undefined,
      });
    }
    if (cleanPulls.length === 0) {
      setError("Add at least one pulled card.");
      return;
    }

    setSubmitting(true);
    try {
      await api.openSealed({
        sealed_inventory_id: item.id,
        pulls: cleanPulls,
      });
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={!!item}
      onClose={onClose}
      title={item ? `Open · ${item.product_name || "sealed item"}` : "Open"}
      width={820}
    >
      <form onSubmit={submit}>
        {error && <div className="form-error">{error}</div>}
        <p className="dim" style={{ fontSize: 12, marginTop: 0 }}>
          Each row creates a raw card in inventory and a pull row tying it
          back to this product. Estimated value at pull powers your hit-rate
          math; leave blank if you don't have a number yet.
        </p>

        <div className="pull-grid">
          <div className="pull-row" style={{ color: "var(--text-faint)", fontSize: 10, textTransform: "uppercase", letterSpacing: 1 }}>
            <div>Card name</div>
            <div>Set</div>
            <div>Number</div>
            <div>Rarity</div>
            <div>Est value $</div>
            <div></div>
          </div>
          {pulls.map((p, i) => (
            <div key={i} className="pull-row">
              <input
                placeholder="e.g. Umbreon ex"
                value={p.card_name}
                onChange={(e) => update(i, { card_name: e.target.value })}
              />
              <input
                placeholder="set"
                value={p.set_name ?? ""}
                onChange={(e) => update(i, { set_name: e.target.value })}
              />
              <input
                placeholder="161/131"
                value={p.card_number ?? ""}
                onChange={(e) => update(i, { card_number: e.target.value })}
              />
              <input
                placeholder="rarity"
                value={p.rarity ?? ""}
                onChange={(e) => update(i, { rarity: e.target.value })}
              />
              <input
                placeholder="0.00"
                value={
                  p.estimated_value_cents_at_pull != null
                    ? (p.estimated_value_cents_at_pull / 100).toFixed(2)
                    : ""
                }
                onChange={(e) =>
                  update(i, {
                    estimated_value_cents_at_pull:
                      parseCents(e.target.value) ?? undefined,
                  })
                }
                className="num"
              />
              <button
                type="button"
                className="x"
                onClick={() => remove(i)}
                disabled={pulls.length === 1}
              >
                ×
              </button>
            </div>
          ))}
        </div>

        <div className="form-actions" style={{ justifyContent: "space-between" }}>
          <button type="button" onClick={add}>+ Add pull</button>
          <div style={{ display: "flex", gap: 8 }}>
            <button type="button" onClick={onClose}>Cancel</button>
            <button type="submit" className="primary" disabled={submitting}>
              {submitting ? "Recording…" : "Record opens"}
            </button>
          </div>
        </div>
      </form>
    </Modal>
  );
}

function emptyPull(): PullInputItem {
  return { card_name: "" };
}
function emptyPullForSet(set_name?: string | null, set_code?: string | null): PullInputItem {
  return {
    card_name: "",
    set_name: set_name ?? undefined,
    set_code: set_code ?? undefined,
  };
}

// ---------- Sell modal ----------

function SellItemModal({
  item,
  onClose,
  onDone,
}: {
  item: InventoryItem | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const today = new Date().toISOString().slice(0, 10);
  const [date, setDate] = useState(today);
  const [venue, setVenue] = useState("");
  const [gross, setGross] = useState("");
  const [fees, setFees] = useState("");
  const [shipping, setShipping] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (item) {
      setDate(today); setVenue(""); setGross(""); setFees("");
      setShipping(""); setNotes(""); setError(null);
    }
  }, [item, today]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!item) return;
    setError(null);
    const grossCents = parseCents(gross);
    if (grossCents == null) return setError("Enter a valid gross amount.");
    const body: SaleCreateBody = {
      inventory_item_id: item.id,
      occurred_at: date,
      venue: venue.trim() || undefined,
      gross_cents: grossCents,
      fees_cents: parseCents(fees) ?? 0,
      shipping_cents: parseCents(shipping) ?? 0,
      notes: notes.trim() || undefined,
    };
    setSubmitting(true);
    try {
      await api.createSale(body);
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal open={!!item} onClose={onClose} title={item ? `Sell · ${describe(item)}` : "Sell"}>
      <form onSubmit={submit}>
        {error && <div className="form-error">{error}</div>}
        <div className="form-grid">
          <div className="form-row">
            <label>Date</label>
            <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </div>
          <div className="form-row">
            <label>Venue</label>
            <input value={venue} onChange={(e) => setVenue(e.target.value)} placeholder="eBay, TCGPlayer, in person…" />
          </div>
          <div className="form-row">
            <label>Gross *</label>
            <input value={gross} onChange={(e) => setGross(e.target.value)} placeholder="850.00" />
          </div>
          <div className="form-row">
            <label>Fees</label>
            <input value={fees} onChange={(e) => setFees(e.target.value)} placeholder="0.00" />
          </div>
          <div className="form-row">
            <label>Shipping</label>
            <input value={shipping} onChange={(e) => setShipping(e.target.value)} placeholder="0.00" />
          </div>
          <div className="form-row">
            <label>Net (auto)</label>
            <input
              readOnly
              tabIndex={-1}
              value={
                parseCents(gross) != null
                  ? centsToDisplay(
                      (parseCents(gross) ?? 0) -
                        (parseCents(fees) ?? 0) -
                        (parseCents(shipping) ?? 0),
                    )
                  : "—"
              }
              className="num"
              style={{ background: "var(--bg-2)" }}
            />
          </div>
          <div className="form-row full">
            <label>Notes</label>
            <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
          </div>
        </div>
        <div className="form-actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="primary" disabled={submitting}>
            {submitting ? "Saving…" : "Record sale"}
          </button>
        </div>
      </form>
    </Modal>
  );
}


// ---------- Submit for grading modal ----------

function SubmitForGradingModal({
  item,
  onClose,
  onDone,
}: {
  item: InventoryItem | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const [company, setCompany] = useState("PSA");
  const [fee, setFee] = useState("");
  const [shipping, setShipping] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (item) {
      setCompany("PSA"); setFee(""); setShipping(""); setNotes(""); setError(null);
    }
  }, [item]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!item) return;
    setError(null);
    const feeCents = parseCents(fee) ?? 0;
    const shipCents = parseCents(shipping) ?? 0;

    setSubmitting(true);
    try {
      await gradingApi.submit({
        company: company.trim(),
        inventory_item_ids: [item.id],
        fee_cents: feeCents,
        shipping_cents: shipCents,
        notes: notes.trim() || undefined,
      });
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal open={!!item} onClose={onClose} title={item ? `Submit for grading · ${describe(item)}` : ""}>
      <form onSubmit={submit}>
        {error && <div className="form-error">{error}</div>}
        <div className="form-grid">
          <div className="form-row">
            <label>Grading company</label>
            <select value={company} onChange={(e) => setCompany(e.target.value)}>
              <option value="PSA">PSA</option>
              <option value="BGS">BGS (Beckett)</option>
              <option value="CGC">CGC</option>
              <option value="TAG">TAG</option>
              <option value="ACE">ACE</option>
              <option value="SGC">SGC</option>
              <option value="DSG">DSG</option>
            </select>
          </div>
          <div className="form-row">
            <label>Grading fee (USD)</label>
            <input value={fee} onChange={(e) => setFee(e.target.value)} placeholder="30.00" />
          </div>
          <div className="form-row">
            <label>Shipping cost (USD)</label>
            <input value={shipping} onChange={(e) => setShipping(e.target.value)} placeholder="15.00" />
          </div>
          <div className="form-row full">
            <label>Notes</label>
            <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Service level, order number, etc." />
          </div>
        </div>
        <div className="form-actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="primary" disabled={submitting}>
            {submitting ? "Submitting…" : "Submit for grading"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

// ---------- Log grade modal ----------

function LogGradeModal({
  item,
  onClose,
  onDone,
}: {
  item: InventoryItem | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const [grade, setGrade] = useState("");
  const [cert, setCert] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (item) { setGrade(""); setCert(""); setNotes(""); setError(null); }
  }, [item]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!item) return;
    setError(null);
    const g = parseFloat(grade);
    if (isNaN(g) || g < 1 || g > 10) {
      setError("Grade must be between 1 and 10.");
      return;
    }

    // Find the grading sub this card belongs to
    setSubmitting(true);
    try {
      const subs = await gradingApi.listSubs("pending");
      const sub = subs.find((s: any) =>
        s.items?.some((i: any) => i.id === item.id)
      );
      if (!sub) {
        setError("Can't find the grading submission for this card. Try using the API directly.");
        setSubmitting(false);
        return;
      }
      await gradingApi.returnGrades({
        sub_id: sub.id,
        grades: [{ inventory_item_id: item.id, grade: g, cert_number: cert.trim() || undefined }],
        notes: notes.trim() || undefined,
      });
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal open={!!item} onClose={onClose} title={item ? `Log grade · ${describe(item)}` : ""}>
      <form onSubmit={submit}>
        {error && <div className="form-error">{error}</div>}
        <p className="dim" style={{ fontSize: 12, marginTop: 0 }}>
          Company: <strong>{item?.grading_company || "?"}</strong>
        </p>
        <div className="form-grid">
          <div className="form-row">
            <label>Grade (1–10)</label>
            <input
              value={grade}
              onChange={(e) => setGrade(e.target.value)}
              placeholder="10"
              autoFocus
              type="number"
              min="1"
              max="10"
              step="0.5"
            />
          </div>
          <div className="form-row">
            <label>Cert number</label>
            <input value={cert} onChange={(e) => setCert(e.target.value)} placeholder="12345678" />
          </div>
          <div className="form-row full">
            <label>Notes</label>
            <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
          </div>
        </div>
        <div className="form-actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="primary" disabled={submitting}>
            {submitting ? "Saving…" : "Log grade"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
