import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "../styles/tokens.css";
import "../ui/theme.css";
import "./admin-app.css";
import { AdminRoot } from "./AdminRoot";

document.documentElement.setAttribute("data-theme", "light");

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <AdminRoot />
  </StrictMode>
);
