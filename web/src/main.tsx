import { createRoot } from "react-dom/client";
// Fonts are served with the application, so no request goes to an outside font service.
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-sans/latin-700.css";
import "@fontsource/ibm-plex-serif/latin-400.css";
import App from "./App";
import "./styles.css";

createRoot(document.getElementById("root")!).render(<App />);
