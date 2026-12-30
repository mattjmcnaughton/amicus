import { useCallback, useEffect, useRef, useState } from "react";
import {
  Button,
  Empty,
  Field,
  Icon,
  Notice,
  Sheet,
  Skeleton,
  inputClass,
  screenTitle,
  rowsClass,
  rowClass,
} from "../../kit";
import type { Actions } from "../actions";
import {
  PROVIDER_KIND_LABELS,
  type Provider,
  type ProviderInput,
  type ProviderKind,
} from "../domain";
import { Failed, useSubmit } from "../log/parts";

const KINDS = Object.keys(PROVIDER_KIND_LABELS) as ProviderKind[];

/** The care providers every claim names: add, edit, and delete one no claim names. */
export function Providers({ actions, onBack }: { actions: Actions; onBack: () => void }) {
  const [providers, setProviders] = useState<Provider[]>();
  const [failed, setFailed] = useState(false);
  const [editing, setEditing] = useState<Provider | "new">();
  const latest = useRef(actions);
  latest.current = actions;
  const load = useCallback(async () => {
    setFailed(false);
    try {
      setProviders(await latest.current.listProviders());
    } catch {
      setFailed(true);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  // A write, then the list again.
  const write = async (change: () => Promise<void>) => {
    await change();
    await load();
  };

  return (
    <div className="space-y-5">
      <div className="space-y-2">
        <Button variant="ghost" icon="left" className="-ml-2.5" onClick={onBack}>
          Log
        </Button>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className={screenTitle}>Providers</h1>
          {providers?.length ? (
            <Button variant="primary" icon="plus" onClick={() => setEditing("new")}>
              Add provider
            </Button>
          ) : null}
        </div>
        <p className="text-sm text-muted">
          Each provider is one record shared by every claim from it, so a rename shows on all of
          them.
        </p>
      </div>

      {failed ? (
        <div className="space-y-3">
          <Notice>Amicus could not load the providers.</Notice>
          <Button onClick={load}>Try again</Button>
        </div>
      ) : !providers ? (
        <Skeleton rows={5} />
      ) : providers.length === 0 ? (
        <Empty
          icon="person"
          title="No providers yet"
          action={
            <Button variant="primary" icon="plus" onClick={() => setEditing("new")}>
              Add provider
            </Button>
          }
        >
          A provider is added for you when a claim names it. Add one here to set its kind, NPI or a
          note first.
        </Empty>
      ) : (
        <ul className={rowsClass}>
          {providers.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                onClick={() => setEditing(p)}
                className={`${rowClass} w-full text-left transition-colors hover:bg-ground-deep`}
              >
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{p.name}</span>
                  <span className="block text-xs text-muted">
                    {[PROVIDER_KIND_LABELS[p.kind], p.npi && `NPI ${p.npi}`, p.note]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </span>
                <span className="shrink-0 text-sm text-muted">
                  {p.claimCount === 0
                    ? "No claims"
                    : `${p.claimCount} claim${p.claimCount === 1 ? "" : "s"}`}
                </span>
                <Icon name="right" className="size-4 text-faint" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {editing && (
        <ProviderSheet
          provider={editing === "new" ? undefined : editing}
          onSave={(input) =>
            write(() =>
              editing === "new"
                ? actions.addProvider(input)
                : actions.updateProvider(editing.id, input),
            )
          }
          onDelete={
            editing === "new" ? undefined : () => write(() => actions.deleteProvider(editing.id))
          }
          onClose={() => setEditing(undefined)}
        />
      )}
    </div>
  );
}

function ProviderSheet({
  provider,
  onSave,
  onDelete,
  onClose,
}: {
  provider?: Provider;
  onSave: (p: ProviderInput) => Promise<void>;
  onDelete?: () => Promise<void>;
  onClose: () => void;
}) {
  const [f, setF] = useState<ProviderInput>({
    name: provider?.name ?? "",
    kind: provider?.kind ?? "professional",
    npi: provider?.npi ?? "",
    note: provider?.note ?? "",
  });
  const [tried, setTried] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const save = useSubmit();
  const errors = {
    name: f.name.trim() ? undefined : "Enter the provider's name.",
    npi: /^(\d{10})?$/.test(f.npi.trim())
      ? undefined
      : "An NPI is 10 digits. Leave it blank if not known.",
  };
  const submit = () => {
    setTried(true);
    if (errors.name || errors.npi) return;
    save.run(() => onSave({ ...f, name: f.name.trim(), npi: f.npi.trim() }), onClose);
  };
  return (
    <Sheet
      title={provider ? "Edit provider" : "Add provider"}
      busy={save.busy}
      onClose={onClose}
      footer={
        confirmDelete && onDelete ? (
          <>
            <span className="mr-auto text-sm text-muted">Delete {provider?.name}?</span>
            <Button onClick={() => setConfirmDelete(false)}>Keep</Button>
            <Button
              variant="danger"
              icon="trash"
              disabled={save.busy}
              onClick={() => save.run(onDelete, onClose)}
            >
              Delete
            </Button>
          </>
        ) : (
          <>
            {onDelete && (
              <Button
                variant="danger"
                icon="trash"
                className="mr-auto"
                onClick={() => {
                  save.clear();
                  setConfirmDelete(true);
                }}
              >
                Delete
              </Button>
            )}
            <Button onClick={onClose} disabled={save.busy}>
              Cancel
            </Button>
            <Button variant="primary" onClick={submit} disabled={save.busy}>
              Save provider
            </Button>
          </>
        )
      }
    >
      <Field label="Name" error={tried ? errors.name : undefined}>
        {(c) => (
          <input
            {...c}
            className={inputClass}
            value={f.name}
            autoComplete="off"
            onChange={(e) => setF({ ...f, name: e.target.value })}
          />
        )}
      </Field>
      <Field label="Kind">
        {(c) => (
          <select
            {...c}
            className={inputClass}
            value={f.kind}
            onChange={(e) => setF({ ...f, kind: e.target.value as ProviderKind })}
          >
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {PROVIDER_KIND_LABELS[k]}
              </option>
            ))}
          </select>
        )}
      </Field>
      <Field
        label="NPI"
        hint="National Provider Identifier, 10 digits, from the bill or EOB. Optional."
        error={tried ? errors.npi : undefined}
      >
        {(c) => (
          <input
            {...c}
            inputMode="numeric"
            autoComplete="off"
            className={inputClass}
            value={f.npi}
            onChange={(e) => setF({ ...f, npi: e.target.value })}
          />
        )}
      </Field>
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
      {provider && provider.claimCount > 0 && (
        <p className="text-xs text-muted">
          {provider.claimCount} claim{provider.claimCount === 1 ? " names" : "s name"} this
          provider.
        </p>
      )}
      <Failed error={save.error} />
    </Sheet>
  );
}
