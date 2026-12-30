import { Outlet, createRootRoute } from "@tanstack/react-router";
import { Suspense, lazy } from "react";

// The router's devtools are for development only. import.meta.env.DEV is false
// in a production build, so the import is dropped from it, and
// scripts/check-dist.mjs fails the build if it comes back.
const Devtools = import.meta.env.DEV
  ? lazy(() =>
      import("@tanstack/router-devtools").then((m) => ({ default: m.TanStackRouterDevtools })),
    )
  : null;

export const Route = createRootRoute({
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
