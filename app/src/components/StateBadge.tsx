/** Inventory state pill. Colour reflects where in the lifecycle the item is. */
import { InventoryState } from "../api";

const COLOR: Record<InventoryState, string> = {
  sealed:    "var(--info)",
  opened:    "var(--text-faint)",
  raw:       "var(--accent)",
  submitted: "var(--warn)",
  graded:    "var(--up)",
  listed:    "var(--info)",
  sold:      "var(--text-dim)",
};

export default function StateBadge({ state }: { state: InventoryState }) {
  return (
    <span
      className="state-badge"
      style={{
        background: "transparent",
        border: `1px solid ${COLOR[state]}`,
        color: COLOR[state],
      }}
    >
      {state}
    </span>
  );
}
