import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/400-italic.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "@/styles/tokens.css";
import "@/styles/theme.css";
import { AdminRoot } from "@/apps/admin/AdminRoot";

document.documentElement.setAttribute("data-theme", "light");

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <AdminRoot />
  </StrictMode>
);
