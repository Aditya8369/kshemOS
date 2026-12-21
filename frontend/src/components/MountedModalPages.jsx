import { useEffect, useState } from "react";
import CaseAuditDrawer from "./CaseAuditDrawer.jsx";
import TransferCoolOffModal from "./TransferCoolOffModal.jsx";
import BankFreezeNoticeModal from "./BankFreezeNoticeModal.jsx";

/*
 * Page wrappers for modal-first components (issue #594): give each a
 * route with an explicit Open button, Escape-to-close, and close wiring,
 * so the backend-backed modals are reachable from the app shell.
 */

export function CaseAuditPage() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open ]);
  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-8">
      <h1 className="text-2xl font-bold text-white">Case Audit Chain</h1>
      <p className="mt-2 text-sm text-[var(--mist)]">
        Hash-chained custody and transition history per incident, with interagency dossier export.
      </p>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="mt-5 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-500"
      >
        Open Case Audit Drawer
      </button>
      {open && <CaseAuditDrawer isOpen={open} onClose={() => setOpen(false)} />}
    </div>
  );
}

export function TransferCoolOffPage() {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open ]);
  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-8">
      <h1 className="text-2xl font-bold text-white">Transfer Cool-Off Guard</h1>
      <p className="mt-2 text-sm text-[var(--mist)]">
        Pause high-risk transfers behind reflection prompts and a trusted-guardian check.
      </p>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="mt-5 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-500"
      >
        Assess a Transfer
      </button>
      {note && <p className="mt-4 text-sm text-emerald-300">{note}</p>}
      {open && (
        <TransferCoolOffModal
          isOpen={open}
          onClose={() => setOpen(false)}
          onTransferResolved={(outcome) => {
            setNote(`Cool-off resolved: ${outcome?.action || outcome || "recorded"}.`);
            setOpen(false);
          }}
        />
      )}
    </div>
  );
}

export function BankFreezeNoticePage() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open ]);
  return (
    <div className="mx-auto max-w-5xl px-4 sm:px-6 py-8">
      <h1 className="text-2xl font-bold text-white">Bank Freeze Notice</h1>
      <p className="mt-2 text-sm text-[var(--mist)]">
        Generate a bank lien/freeze notice for a suspect account and incident.
      </p>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="mt-5 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-500"
      >
        Draft Freeze Notice
      </button>
      {open && <BankFreezeNoticeModal isOpen={open} onClose={() => setOpen(false)} />}
    </div>
  );
}
