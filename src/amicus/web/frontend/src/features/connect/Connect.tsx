import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useEffect, useState } from "react";
import {
  Button,
  Card,
  Field,
  Kit,
  Logo,
  Notice,
  Skeleton,
  buttonClass,
  inputClass,
  sectionLabel,
} from "../../kit";
import {
  ApiError,
  type EntitySummary,
  type OAuthRequest,
  answerOAuth,
  getOAuthRequest,
  getSession,
} from "../api";

/** Where signing in returns to: only a consent page. */
const RETURN_KEY = "amicus.returnTo";

/** The consent page to go back to after signing in, once. */
export function takeReturnTo(): string | null {
  const back = sessionStorage.getItem(RETURN_KEY);
  sessionStorage.removeItem(RETURN_KEY);
  return back && /^\/connect\/[0-9a-f-]{36}$/.test(back) ? back : null;
}

type Answer = { name: string; entityId: string } | null;

/**
 * An app, such as Claude, asks to connect through OAuth: who it is, which Entity it may reach,
 * and the person's answer. The app's name and hosts are its own claims, shown only as text.
 */
export function Consent({
  request,
  entities,
  onAnswer,
}: {
  request: OAuthRequest;
  entities: EntitySummary[];
  /** Resolves when the answer is saved; the page then leaves for the app. */
  onAnswer: (answer: Answer) => Promise<void>;
}) {
  const [name, setName] = useState(request.client_name);
  const [entityId, setEntityId] = useState(entities.length === 1 ? entities[0].id : "");
  const armed = useArmed();
  // The answer being sent or sent, and any refusal of it.
  const [sent, setSent] = useState<{ answer: Answer; done: boolean }>();
  const [error, setError] = useState("");
  const send = async (answer: Answer) => {
    setError("");
    setSent({ answer, done: false });
    try {
      await onAnswer(answer);
      setSent({ answer, done: true });
    } catch (e) {
      setSent(undefined);
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    }
  };
  const pending = sent !== undefined && !sent.done;

  if (sent?.done) {
    return (
      <Page>
        <Card className="space-y-1">
          <h1 className={sectionLabel}>
            {sent.answer ? `${sent.answer.name} is connected` : "Not connected"}
          </h1>
          <p className="text-sm text-muted [overflow-wrap:anywhere]">
            Taking you back to {request.redirect_host}…
          </p>
        </Card>
      </Page>
    );
  }
  return (
    <Page>
      <Card className="space-y-4">
        <h1 className={`${sectionLabel} [overflow-wrap:anywhere]`}>
          {request.client_name} wants to connect
        </h1>
        {/* What the app says of itself, and the account it would reach. */}
        <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1.5 text-sm">
          <dt className="text-muted">From</dt>
          <dd className="[overflow-wrap:anywhere]">{request.client_host}</dd>
          <dt className="text-muted">Returns to</dt>
          <dd className="[overflow-wrap:anywhere]">{request.redirect_host}</dd>
          <dt className="text-muted">Account</dt>
          <dd className="[overflow-wrap:anywhere]">{request.email}</dd>
        </dl>
        <Field label="Entity">
          {(control) => (
            <select
              {...control}
              className={inputClass}
              value={entityId}
              onChange={(e) => setEntityId(e.target.value)}
            >
              {entities.length > 1 && <option value="">Choose one</option>}
              {entities.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.name}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Name it">
          {(control) => (
            <input
              {...control}
              className={inputClass}
              value={name}
              maxLength={64}
              autoComplete="off"
              onChange={(e) => setName(e.target.value)}
            />
          )}
        </Field>
        <p className="text-sm text-muted">
          It can do what this Entity's Settings allow outside agents to do. What it reads goes to
          its own AI provider. Disconnect it any time in Settings.
        </p>
        {request.loopback && (
          <Notice tone="honey">
            This app runs on a computer. Connect it only if you just started it there yourself.
          </Notice>
        )}
        {error && <Notice>{error}</Notice>}
        <div className="flex flex-wrap gap-2">
          <Button
            variant="primary"
            disabled={!armed || !name.trim() || !entityId || pending}
            onClick={() => send({ name: name.trim(), entityId })}
          >
            {pending && sent?.answer ? "Connecting…" : "Connect"}
          </Button>
          <Button variant="ghost" disabled={pending} onClick={() => send(null)}>
            Don't connect
          </Button>
        </div>
      </Card>
    </Page>
  );
}

const REFUSALS: Record<string, string> = {
  client_not_found: "Amicus couldn't confirm which app this is, so it wasn't connected.",
  redirect_not_listed:
    "The app asked to send you somewhere it doesn't list as its own, so Amicus stopped.",
  busy: "Too many apps have asked to connect this hour. Try again later.",
};

/** A request Amicus refused before asking anyone. An unknown code is never echoed. */
export const ConnectRefused = ({ code }: { code: string | null }) => (
  <Ended title="That app couldn't connect">
    {(code && REFUSALS[code]) || "The app asked in a way Amicus doesn't support."}
  </Ended>
);

/** The consent page on the API, signing in first if needed. */
export function LiveConnect({ id }: { id: string }) {
  const session = useQuery({ queryKey: ["session"], queryFn: getSession, retry: false });
  const request = useQuery({
    queryKey: ["oauth-request", id],
    queryFn: () => getOAuthRequest(id),
    enabled: session.isSuccess,
    retry: false,
    staleTime: Number.POSITIVE_INFINITY,
  });
  if (session.isError) {
    const signedOut = session.error instanceof ApiError && session.error.status === 401;
    if (!signedOut) return <Ended title="Amicus could not be reached">Try again.</Ended>;
    return (
      <Page>
        <Card className="space-y-3">
          <h1 className={sectionLabel}>Sign in to connect an app</h1>
          <a
            className={buttonClass("primary")}
            href="/api/auth/login"
            onClick={() => sessionStorage.setItem(RETURN_KEY, `/connect/${id}`)}
          >
            Sign in
          </a>
        </Card>
      </Page>
    );
  }
  if (request.isError) {
    return <Ended title="This request can't be answered">{request.error.message}</Ended>;
  }
  if (!session.data || !request.data)
    return (
      <Page>
        <Skeleton rows={2} />
      </Page>
    );
  return (
    <Consent
      request={request.data}
      entities={session.data.entities}
      onAnswer={async (answer) => {
        const { redirect_to } = await answerOAuth(id, answer);
        window.location.assign(redirect_to);
      }}
    />
  );
}

/** A page with no shell around it, under the logo, as signing in is. */
const Page = ({ children }: { children: ReactNode }) => (
  <Kit className="grid min-h-dvh place-items-center p-6">
    <main className="w-full max-w-sm space-y-5">
      <Logo />
      {children}
    </main>
  </Kit>
);

const Ended = ({ title, children }: { title: string; children: ReactNode }) => (
  <Page>
    <Card className="space-y-3">
      <h1 className={sectionLabel}>{title}</h1>
      <Notice>{children}</Notice>
      <a className={buttonClass()} href="/">
        Open Amicus
      </a>
    </Card>
  </Page>
);

/**
 * Whether Connect may be pressed: only once this page has been in front for a moment. Another
 * site can open it in a popup under the pointer, so that a double click's second lands here.
 */
function useArmed(): boolean {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const update = () => {
      clearTimeout(timer);
      setArmed(false);
      if (document.hasFocus()) timer = setTimeout(() => setArmed(true), 600);
    };
    update();
    window.addEventListener("focus", update);
    window.addEventListener("blur", update);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("focus", update);
      window.removeEventListener("blur", update);
    };
  }, []);
  return armed;
}
