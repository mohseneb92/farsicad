# Welcome / Home — EBRA CAD

## Scope of this implementation
The application opens the Welcome window before entering a modeling workspace. The first completed screen is Home; navigation includes Home, Recent, Learn, and Alerts.

## Home behavior
- Create Part opens the existing Part workspace directly; no template/unit wizard interrupts the workflow.
- Assembly and Drawing remain visible but disabled until their dedicated workspaces are implemented.
- Open Project selects an existing EBRA CAD document and loads it into the Part workspace.
- Advanced Document Settings stores the default template and units in application settings.
- Recent projects are persisted locally, de-duplicated, and opened by double-click.

## Visual direction
Industrial engineering appearance: deep navy surfaces, restrained orange accent, clear typographic hierarchy, compact cards, and EBRA CAD branding. The Welcome screen is a navigation surface, not the final CAD workspace styling.

## Acceptance checks
- App launch shows Welcome / Home.
- Four navigation sections switch correctly.
- Part opens the current modeling workspace.
- Existing .fcd files can be opened from Home or Recent.
- Recent paths persist and are de-duplicated.
- Advanced settings persist default template and unit choices.
- Assembly and Drawing are visibly present but unavailable until implemented.
