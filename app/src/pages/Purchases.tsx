/** Purchases page — Phase 2.
 *  KPI strip (total / this month / by-kind), table of recent purchases, and
 *  a modal for adding a new purchase that also creates inventory rows for
 *  sealed products and singles. */
import { useEffect, useState } from "react";
import {
  api,
  Purchase,
  PRODUCT_KINDS,
  ProductKind,
  PurchaseCreateBody,
  SEALED_KINDS,
} from "../api";
import { centsToDisplay, parseCents } from "../utils/money";
import Modal from "../components/Modal";

export default function Purchases() {
  const [items, setItems] = useState<Purchase[]>([]);
  const [totals, setTotals] = useState<Awaited<ReturnType<typeof api.purchaseTotals>> | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try {
      const [list, t] = await Promise.all([
        api.listPurchases(),
        api.purchaseTotals(),
      ]);
      setItems(list);
      setTotals(t);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  useEffect(() => { refresh(); }, []);

  return (
    <>
      <div className="kpi-grid">
        <Tile label="Lifetime spend" value={centsToDisplay(totals?.total_cents ?? 0)} />
        <Tile label="This month" value={centsToDisplay(totals?.month_to_date_cents ?? 0)} />
        <Tile label="Recorded purchases" value={String(items.length)} mono />
      </div>

      {error && <div className="form-error">{error}</div>}

      <div className="panel">
        <div className="panel-header">
          <span className="title">Recent purchases</span>
          <button className="primary" onClick={() => setShowForm(true)}>
            + New purchase
          </button>
        </div>
        <div className="panel-body" style={{ padding: 0 }}>
          {items.length === 0 ? (
            <div className="empty">
              <h2>No purchases yet</h2>
              <p>Click "New purchase" to log your first one.</p>
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Vendor</th>
                  <th>Product</th>
                  <th>Kind</th>
                  <th className="right">Qty</th>
                  <th className="right">Unit</th>
                  <th className="right">Total</th>
                </tr>
              </thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.id}>
                    <td className="num dim">{p.occurred_at.slice(0, 10)}</td>
                    <td>{p.vendor || <span className="faint">—</span>}</td>
                    <td>{p.product_name}</td>
                    <td className="dim">{p.product_kind}</td>
                    <td className="right num">{p.quantity}</td>
                    <td className="right num">{centsToDisplay(p.unit_cost_cents, p.currency)}</td>
                    <td className="right num">{centsToDisplay(p.total_cost_cents, p.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <PurchaseFormModal
        open={showForm}
        onClose={() => setShowForm(false)}
        onCreated={() => {
          setShowForm(false);
          refresh();
        }}
      />
    </>
  );
}

function Tile({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="kpi">
      <div className="label">{label}</div>
      <div className={`value ${mono ? "" : ""}`}>{value}</div>
    </div>
  );
}

function PurchaseFormModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}) {
  const today = new Date().toISOString().slice(0, 10);
  const [date, setDate] = useState(today);
  const [vendor, setVendor] = useState("");
  const [productName, setProductName] = useState("");
  const [kind, setKind] = useState<ProductKind>("booster_box");
  const [qty, setQty] = useState("1");
  const [unitCost, setUnitCost] = useState("");
  const [setName, setSetName] = useState("");
  const [setCode, setSetCode] = useState("");
  const [cardName, setCardName] = useState("");
  const [cardNumber, setCardNumber] = useState("");
  const [rarity, setRarity] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isSealed = SEALED_KINDS.has(kind);
  const isSingle = kind === "single_card";

  function reset() {
    setDate(today); setVendor(""); setProductName("");
    setKind("booster_box"); setQty("1"); setUnitCost("");
    setSetName(""); setSetCode("");
    setCardName(""); setCardNumber(""); setRarity("");
    setNotes(""); setError(null);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    const cents = parseCents(unitCost);
    if (cents == null) return setError("Enter a valid unit cost.");
    if (!productName.trim()) return setError("Product name is required.");
    if (isSingle && !cardName.trim())
      return setError("Card name is required for singles.");

    const body: PurchaseCreateBody = {
      occurred_at: date,
      vendor: vendor.trim() || undefined,
      product_name: productName.trim(),
      product_kind: kind,
      quantity: Math.max(1, parseInt(qty) || 1),
      unit_cost_cents: cents,
      notes: notes.trim() || undefined,
      set_name: setName.trim() || undefined,
      set_code: setCode.trim() || undefined,
      card_name: isSingle ? cardName.trim() : undefined,
      card_number: cardNumber.trim() || undefined,
      rarity: rarity.trim() || undefined,
    };

    setSubmitting(true);
    try {
      await api.createPurchase(body);
      reset();
      onCreated();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="New purchase" width={620}>
      <form onSubmit={submit}>
        {error && <div className="form-error">{error}</div>}

        <div className="form-grid">
          <Field label="Date">
            <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label="Vendor">
            <input value={vendor} onChange={(e) => setVendor(e.target.value)} placeholder="TCGPlayer, eBay, local…" />
          </Field>

          <Field label="Product name *" full>
            <input
              value={productName}
              onChange={(e) => setProductName(e.target.value)}
              placeholder={isSingle ? "e.g. Umbreon ex 161/131" : "e.g. Prismatic Evolutions Booster Box"}
              autoFocus
            />
          </Field>

          <Field label="Kind">
            <select value={kind} onChange={(e) => setKind(e.target.value as ProductKind)}>
              {PRODUCT_KINDS.map((p) => (
                <option key={p.value} value={p.value}>{p.label}</option>
              ))}
            </select>
          </Field>
          <Field label="Quantity">
            <input type="number" min="1" value={qty} onChange={(e) => setQty(e.target.value)} />
          </Field>

          <Field label="Unit cost (USD) *">
            <input
              value={unitCost}
              onChange={(e) => setUnitCost(e.target.value)}
              placeholder="249.99"
            />
          </Field>
          <Field label="Total (auto)">
            <input
              readOnly
              tabIndex={-1}
              value={
                parseCents(unitCost) != null
                  ? `$${(((parseCents(unitCost) ?? 0) * (parseInt(qty) || 1)) / 100).toFixed(2)}`
                  : "—"
              }
              className="num"
              style={{ background: "var(--bg-2)" }}
            />
          </Field>

          {(isSealed || isSingle) && (
            <>
              <Field label="Set name">
                <input value={setName} onChange={(e) => setSetName(e.target.value)} placeholder="Prismatic Evolutions" />
              </Field>
              <Field label="Set code">
                <input value={setCode} onChange={(e) => setSetCode(e.target.value)} placeholder="sv8pt5" />
              </Field>
            </>
          )}

          {isSingle && (
            <>
              <Field label="Card name *">
                <input value={cardName} onChange={(e) => setCardName(e.target.value)} placeholder="Umbreon ex" />
              </Field>
              <Field label="Card number">
                <input value={cardNumber} onChange={(e) => setCardNumber(e.target.value)} placeholder="161/131" />
              </Field>
              <Field label="Rarity" full>
                <input value={rarity} onChange={(e) => setRarity(e.target.value)} placeholder="Special Illustration Rare" />
              </Field>
            </>
          )}

          <Field label="Notes" full>
            <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
          </Field>
        </div>

        <div className="form-actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button type="submit" className="primary" disabled={submitting}>
            {submitting ? "Saving…" : "Save purchase"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function Field({
  label,
  children,
  full,
}: {
  label: string;
  children: React.ReactNode;
  full?: boolean;
}) {
  return (
    <div className={`form-row ${full ? "full" : ""}`}>
      <label>{label}</label>
      {children}
    </div>
  );
}
