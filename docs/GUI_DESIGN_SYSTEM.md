# GUI design system — Phase 18.0

Goal: professional, approachable, all-purpose research workspace inspired by Maya's dockable workspaces, Photoshop's contextual tools and Excel's editable tables. Do not copy proprietary assets. Progressive disclosure: common actions visible, advanced actions contextual. Preserve keyboard access, readable labels, explicit errors, undo/revision history and researcher approval. No destructive silent edits.

Implemented: immutable light/dark palette, system theme resolution, scoped Qt stylesheet, scale 85–150%, six workspace names and standalone preview. Run `python -m scripts.preview_design_system`. Preview navigation is intentionally disabled; no production data is loaded. System theme changes are connected in the preview. Theme adapter uses existing PySide6; no new dependencies. Contrast checks cover normal text pairs, not complete accessibility certification.

Roadmap: 18.1 dockable main window and real video; 18.2 subject/track tables; 18.3 behaviour/ethogram editing; 18.4 timeline and segments; 18.5 review and research; 18.6 overlays and persisted themes; 18.7 cancellable background tasks; 18.8 configurable shortcuts, undo and session recovery; 18.9 native usability and integration tests. Include search, contextual menus, tooltips, editable settings, reset layout, high DPI and multi-monitor testing. Windows/Linux/macOS packaging in phase 22. Native Windows COM diagnostics remain open. No automatic approval or identity assignment.

The preview is not a replacement for existing GUI modules. Native Qt execution and visual verification are pending because PySide6 is unavailable in the development container.
