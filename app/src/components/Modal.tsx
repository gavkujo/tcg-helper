/** Tiny modal overlay. No portal, no animation libs — keeps Phase 2 simple.
 *  Esc closes; click on backdrop closes. */
import { useEffect } from "react";

export default function Modal({
  open,
  onClose,
  title,
  children,
  width = 560,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  width?: number;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal"
        style={{ width }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <span className="title">{title}</span>
          <button onClick={onClose}>close</button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}
