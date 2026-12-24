// Load Mermaid with the ELK layout, which its default build does not contain.
// Material uses window.mermaid when it exists instead of loading its own copy.
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
import elkLayouts from "https://cdn.jsdelivr.net/npm/@mermaid-js/layout-elk@0/dist/mermaid-layout-elk.esm.min.mjs";

mermaid.registerLayoutLoaders(elkLayouts);
window.mermaid = mermaid;
