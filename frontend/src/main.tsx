import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { NoticeProvider } from "./components/ui";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <NoticeProvider>
      <App />
    </NoticeProvider>
  </StrictMode>,
);
