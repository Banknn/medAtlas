import "@fontsource-variable/inter";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import "@/core/theme/tokens.css";
import "@/core/theme/global.css";
import { initI18n } from "@/core/i18n";
import { AppProviders } from "@/core/providers/AppProviders";
import { routes } from "@/pages/routes";

initI18n();
const router = createBrowserRouter(routes);

const container = document.getElementById("root");
if (!container) throw new Error("Missing #root element in index.html");

createRoot(container).render(
  <StrictMode>
    <AppProviders>
      <RouterProvider router={router} />
    </AppProviders>
  </StrictMode>,
);
