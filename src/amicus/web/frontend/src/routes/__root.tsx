import { Link, Outlet, createRootRoute } from "@tanstack/react-router";
import { Suspense, lazy } from "react";
import { Empty, Kit, Logo, buttonClass } from "../kit";

// The router's devtools are for development only, and only when asked for
// (VITE_DEVTOOLS=1), because their button sits on the phone's tabs and the chat's
// Send. import.meta.env.DEV is false in a production build, so the import is
// dropped from it, and scripts/check-dist.mjs fails the build if it comes back.
const Devtools =
  import.meta.env.DEV && import.meta.env.VITE_DEVTOOLS
    ? lazy(() =>
        import("@tanstack/router-devtools").then((m) => ({ default: m.TanStackRouterDevtools })),
      )
    : null;

export const Route = createRootRoute({
  // An address that is not a page: say so, and offer the way back.
  notFoundComponent: () => (
    <Kit className="grid min-h-dvh place-items-center p-6">
      <main className="w-full max-w-sm space-y-5">
        <Logo />
        <Empty
          icon="search"
          title="This page does not exist"
          action={
            <Link to="/" className={buttonClass("primary")}>
              Go to the Log
            </Link>
          }
        >
          The address may be mistyped, or the page may have moved.
        </Empty>
      </main>
    </Kit>
  ),
  component: () => (
    <>
      <Outlet />
      {Devtools && (
        <Suspense>
          <Devtools />
        </Suspense>
      )}
    </>
  ),
});
