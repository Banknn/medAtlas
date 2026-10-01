import type { RouteObject } from "react-router";
import { AppShell } from "@/components/layout/AppShell";
import { DevStatesPage } from "./DevStatesPage";
import { NotFoundPage } from "./NotFoundPage";
import { StatusPage } from "./StatusPage";

/** The route table: which page renders at which URL. Pages compose modules and components. */
export const routes: RouteObject[] = [
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <StatusPage /> },
      ...(import.meta.env.DEV ? [{ path: "dev/states", element: <DevStatesPage /> }] : []),
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
