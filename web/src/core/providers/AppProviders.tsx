import { QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { createQueryClient } from "../query/queryClient";

const queryClient = createQueryClient();

/** Application-wide providers. Translations are initialised before the app renders (see main.tsx). */
export function AppProviders({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
