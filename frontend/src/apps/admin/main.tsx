import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/inter/400.css";
import "@fontsource/inter/400-italic.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@/styles/tokens.css";
import "@/styles/theme.css";
import { AdminRoot } from "@/apps/admin/AdminRoot";

document.documentElement.setAttribute("data-theme", "light");

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <AdminRoot />
  </StrictMode>
);
