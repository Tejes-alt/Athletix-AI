# Control checklist

Automated run on 2026-12-24 in Chrome against the real API and MongoDB, with a stub in place of the AI provider. 78 checks, 78 passed, 0 failed.
Load and send errors were forced by intercepting requests. No screen reader was used.

| Area | Control | Result |
|---|---|---|
| Navigation | Dashboard (/) | Pass |
| Navigation | Performance Lab (/lab) | Pass |
| Navigation | New Assessment (/lab/new) | Pass |
| Navigation | Assessment History (/lab/history) | Pass |
| Navigation | Technique Comparison (/lab/compare) | Pass |
| Navigation | AI Coach (/coach) | Pass |
| Navigation | Training Arena (/training) | Pass |
| Navigation | Training Plan (/training/plan) | Pass |
| Navigation | Athlete Evolution (/athlete) | Pass |
| Navigation | Digital Twin (/athlete/twin) | Pass |
| Navigation | Research Lab (/research) | Pass |
| Navigation | Usage Analytics (/usage) | Pass |
| Navigation | Settings (/settings) | Pass |
| Navigation | Collapse and expand sidebar | Pass |
| Navigation | Skip to content link | Pass |
| Navigation | Mobile menu: open, Escape closes and restores focus, link closes | Pass |
| Dashboard | Ask the AI Coach | Pass |
| Dashboard | Analyse a squat | Pass |
| Dashboard | Open latest report | Pass |
| Dashboard | Open assessment history | Pass |
| Dashboard | Recent activity row opens its report | Pass |
| Dashboard | Load errors show a working Try again button | Pass |
| New assessment | Analyse is disabled with no photo | Pass |
| New assessment | Wrong file type is rejected | Pass |
| New assessment | Oversized file is rejected | Pass |
| New assessment | Choose photo, preview, Remove photo | Pass |
| New assessment | Drag and drop a photo | Pass |
| New assessment | Failure shows Retry analysis | Pass |
| New assessment | Double click sends one upload | Pass |
| Report | Explain with AI (one request on double click) | Pass |
| Report | Explain with AI failure shows Retry | Pass |
| Report | Back to history | Pass |
| Report | Start another analysis | Pass |
| Report | Delete: cancel keeps the record | Pass |
| Report | Delete: confirm removes the record | Pass |
| Report | Missing record shows Try again | Pass |
| History | Reload fetches once | Pass |
| History | Open report row | Pass |
| History | New assessment | Pass |
| History | Load error and Try again | Pass |
| Comparison | Selectors, same-choice guard, Compare, Discuss with AI Coach | Pass |
| AI Coach | Prompt: Explain my latest squat assessment. | Pass |
| AI Coach | Prompt: What technique issues should I prioritise? | Pass |
| AI Coach | Prompt: Explain my knee and hip angles. | Pass |
| AI Coach | Prompt: What should I improve in my next session? | Pass |
| AI Coach | Prompt: compare two latest | Pass |
| AI Coach | Sport dropdown, context radios, selectors | Pass |
| AI Coach | Send is disabled when empty | Pass |
| AI Coach | Ctrl+Enter and double submit send once | Pass |
| AI Coach | Send failure keeps draft and offers Retry | Pass |
| AI Coach | New conversation | Pass |
| AI Coach | Open a saved conversation | Pass |
| AI Coach | Delete conversation: cancel keeps it | Pass |
| AI Coach | Delete conversation: confirm removes it | Pass |
| AI Coach | Open the comparison page link | Pass |
| Usage | Date presets set pressed state and dates | Pass |
| Usage | From and To filters, invalid range message | Pass |
| Usage | Every data-table disclosure opens (assessments) | Pass |
| Usage | Charts respond to arrow keys | Pass |
| Usage | Tabs: click and arrow keys | Pass |
| Usage | Provider filter | Pass |
| Usage | Model filter | Pass |
| Usage | Status filter | Pass |
| Usage | Request log Next and Previous | Pass |
| Usage | Load error and Try again | Pass |
| Coming soon / not found | /training: Go to Dashboard | Pass |
| Coming soon / not found | /training: Analyse a squat | Pass |
| Coming soon / not found | /settings: Go to Dashboard | Pass |
| Coming soon / not found | /settings: Analyse a squat | Pass |
| Coming soon / not found | /nope: Go to Dashboard | Pass |
| Keyboard | Visible focus on every Tab stop: / | Pass |
| Keyboard | Visible focus on every Tab stop: /lab/new | Pass |
| Keyboard | Visible focus on every Tab stop: /lab/history | Pass |
| Keyboard | Visible focus on every Tab stop: /lab/compare | Pass |
| Keyboard | Visible focus on every Tab stop: /coach | Pass |
| Keyboard | Visible focus on every Tab stop: /usage | Pass |
| Keyboard | Visible focus on every Tab stop: /training | Pass |
| All pages | No uncaught page errors during the audit | Pass |
