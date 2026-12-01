import { createRoot } from "react-dom/client";
import "@zakisheriff/liquid-glass/styles.css";
import "./styles.css";
import { Analytics } from "@vercel/analytics/react";
import App from "./App.jsx";

createRoot(document.getElementById("root")).render(
  <>
    <App />
    <Analytics />
  </>
);
