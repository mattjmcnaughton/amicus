import { useState } from "react";
import { Button, Field, Sheet, inputClass } from "../../kit";
import type { Visit, VisitInput } from "../domain";
import { Check, Failed, FieldGrid, useSubmit } from "./parts";

/** Edit a visit: what it was, and whether every claim is in or none is expected. */
export function VisitSheet({
  visit,
  people,
  onSave,
  onDelete,
  onClose,
}: {
  visit: Visit;
  people: string[];
  onSave: (v: VisitInput) => Promise<void>;
  onDelete: () => Promise<void>;
  onClose: () => void;
}) {
  const [f, setF] = useState<VisitInput>({
    date: visit.date,
    patient: visit.patient,
    summary: visit.summary,
    note: visit.note,
    allClaimsIn: visit.allClaimsIn,
    noClaimExpected: visit.noClaimExpected,
    providerId: visit.providerId,
    category: visit.category,
  });
  const [confirmDelete, setConfirmDelete] = useState(false);
  const save = useSubmit();
  const summaryError = f.summary.trim() ? undefined : "Say what the visit was.";
  return (
    <Sheet
      title="Edit visit"
      busy={save.busy}
      onClose={onClose}
      footer={
        confirmDelete ? (
          <>
            <span className="mr-auto text-sm text-muted">
              Its claims stay, under Needs a visit.
            </span>
            <Button onClick={() => setConfirmDelete(false)}>Keep</Button>
            <Button
              variant="danger"
              icon="trash"
              disabled={save.busy}
              onClick={() => save.run(onDelete, onClose)}
            >
              Delete visit
            </Button>
          </>
        ) : (
          <>
            <Button
              variant="danger"
              icon="trash"
              className="mr-auto"
              onClick={() => setConfirmDelete(true)}
            >
              Delete
            </Button>
            <Button onClick={onClose} disabled={save.busy}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={save.busy || !!summaryError}
              onClick={() => save.run(() => onSave({ ...f, summary: f.summary.trim() }), onClose)}
            >
              Save visit
            </Button>
          </>
        )
      }
    >
      <Field label="Summary" error={summaryError}>
        {(c) => (
          <input
            {...c}
            className={inputClass}
            value={f.summary}
            onChange={(e) => setF({ ...f, summary: e.target.value })}
          />
        )}
      </Field>
      <FieldGrid>
        <Field label="Date of service">
          {(c) => (
            <input
              {...c}
              type="date"
              className={inputClass}
              value={f.date}
              onChange={(e) => setF({ ...f, date: e.target.value })}
            />
          )}
        </Field>
        <Field
          label="Patient"
          hint={visit.claimIds.length ? "Unlink its claims to change the patient." : undefined}
        >
          {(c) => (
            <select
              {...c}
              className={inputClass}
              value={f.patient}
              disabled={visit.claimIds.length > 0}
              onChange={(e) => setF({ ...f, patient: e.target.value })}
            >
              {people.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          )}
        </Field>
      </FieldGrid>
      <Field label="Note">
        {(c) => (
          <textarea
            {...c}
            rows={2}
            className={`${inputClass} py-2`}
            value={f.note}
            onChange={(e) => setF({ ...f, note: e.target.value })}
          />
        )}
      </Field>
      <div>
        <Check
          label="All claims in"
          hint="Every provider from this visit has billed the plan."
          checked={f.allClaimsIn}
          onChange={(allClaimsIn) => setF({ ...f, allClaimsIn })}
        />
        <Check
          label="No claim expected"
          hint="Nothing will be billed to the plan, such as a self-pay visit."
          checked={f.noClaimExpected}
          onChange={(noClaimExpected) => setF({ ...f, noClaimExpected })}
        />
      </div>
      <Failed error={save.error} />
    </Sheet>
  );
}
