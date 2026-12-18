import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/inter/400.css";
import "@fontsource/inter/400-italic.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@/styles/tokens.css";
import "@/styles/theme.css";
import { ChatRoot } from "./ChatRoot";

// Thiết kế Calm chỉ có bảng sáng.
document.documentElement.setAttribute("data-theme", "light");

// App sinh viên chỉ có /chat (mở trên trình duyệt hoặc WebView ?embed=1) và /login.
const { pathname, search } = window.location;
if (pathname !== "/chat" && pathname !== "/login") {
  window.history.replaceState(null, "", `/chat${search}`);
}

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <ChatRoot />
  </StrictMode>
);
